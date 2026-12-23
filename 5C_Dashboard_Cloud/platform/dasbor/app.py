"""Aplikasi web & REST API Dasbor Pemantauan Kelas 5C (D1-D6 + Registri/Kampanye OTA)."""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import threading
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from laporan_otomatis.jalankan_rantai import run_full_report_chain
from platform.basisdata.db import ROOT_DIR, get_db_path, init_db, session
from platform.ingestion.ingestor import MQTTIngestor
from platform.ingestion.validator import (
    GAS_CLASSES,
    WIB,
    normalize_gas_classification,
    parse_iso_wib,
    to_iso_wib,
)
from platform.ota_server.chunker import OTADispatcher
from platform.ota_server.monitor import get_ota_overview
from platform.ota_server.registri import list_firmware, register_firmware

load_dotenv()
logger = logging.getLogger("dasbor")
STATIC_DIR = Path(__file__).resolve().parent / "static"


class CreateCampaignRequest(BaseModel):
    firmware_id: int
    device_id: str
    tenant: str = os.getenv("MQTT_TENANT", "g02-g12")
    chunk_size_byte: int = 2048
    timeout_unduh_s: int = 600
    rate_limit_ms: int = 50
    kirim_mqtt: bool = True


class CreateReportRequest(BaseModel):
    awal: Optional[str] = None
    akhir: Optional[str] = None
    skip_pdf: bool = False


_REPORT_LOCK = threading.Lock()


def _range_cutoff(rentang: str) -> Optional[str]:
    now = datetime.now(WIB)
    mapping = {
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "6h": timedelta(hours=6),
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
    }
    delta = mapping.get(rentang)
    if delta is None:
        return None
    return to_iso_wib(now - delta)


def _normalize_iso_bound(raw: Optional[str]) -> Optional[str]:
    """Menormalisasi input tanggal/waktu HTML (`YYYY-MM-DDTHH:MM` WIB atau ISO-8601) ke string WIB (`+07:00`)."""
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    if len(s) == 16 and "T" in s:
        s += ":00+07:00"
    return to_iso_wib(parse_iso_wib(s))


def _query_historical(
    db_path: Path | str,
    sumber: str,
    device_id: Optional[str],
    subtopik: Optional[str],
    mode: Optional[str],
    awal: Optional[str],
    akhir: Optional[str],
    exclude_synthetic: bool,
    limit: int,
    offset: int,
) -> Dict[str, Any]:
    """Mengambil data historis beserta jumlah total & ringkasan secara konsisten di SQLite/PostgreSQL."""
    t_awal = _normalize_iso_bound(awal)
    t_akhir = _normalize_iso_bound(akhir)
    clauses: list[str] = []
    params: list[Any] = []

    if sumber == "surat_mati":
        if device_id:
            clauses.append("device_id_topik = ?")
            params.append(device_id)
        if subtopik:
            clauses.append("alasan_penolakan = ?")
            params.append(subtopik)
        if t_awal:
            clauses.append("ts_terima >= ?")
            params.append(t_awal)
        if t_akhir:
            clauses.append("ts_terima <= ?")
            params.append(t_akhir)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with session(db_path) as conn:
            total = conn.execute(f"SELECT COUNT(*) AS c FROM surat_mati {where_sql}", params).fetchone()["c"]
            rows = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT id, ts_terima, device_id_topik, topik, alasan_penolakan, detail, ukuran_byte
                    FROM surat_mati
                    {where_sql}
                    ORDER BY ts_terima DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    [*params, limit, offset],
                ).fetchall()
            ]
        return {
            "sumber": sumber,
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "ringkasan": {"total_baris": int(total), "rata_nilai": None, "rata_latensi_ms": None},
            "data": rows,
        }

    # Tabel telemetri atau kejadian
    if device_id:
        clauses.append("device_id = ?")
        params.append(device_id)
    if subtopik:
        clauses.append("subtopik = ?")
        params.append(subtopik)
    if mode:
        clauses.append("mode = ?")
        params.append(mode)
    if exclude_synthetic:
        clauses.append("synthetic = 0")
    if t_awal:
        clauses.append("ts_efektif >= ?")
        params.append(t_awal)
    if t_akhir:
        clauses.append("ts_efektif <= ?")
        params.append(t_akhir)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with session(db_path) as conn:
        if sumber == "telemetri":
            agg = dict(
                conn.execute(
                    f"""
                    SELECT COUNT(*) AS total_baris,
                           AVG(nilai_inferensi) AS rata_nilai,
                           AVG(latensi_ms) AS rata_latensi_ms,
                           MIN(ts_efektif) AS waktu_pertama,
                           MAX(ts_efektif) AS waktu_terakhir
                    FROM telemetri
                    {where_sql}
                    """,
                    params,
                ).fetchone()
            )
            rows = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT id, ts_efektif, ts_terima, device_id, tenant, subtopik, fw_version,
                           slot_aktif, kelas_gas, nama_gas, mode, synthetic, label_inferensi,
                           nilai_inferensi, skor_kepercayaan, latensi_ms, di_luar_rentang, msg_id
                    FROM telemetri
                    {where_sql}
                    ORDER BY ts_efektif DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    [*params, limit, offset],
                ).fetchall()
            ]
        else:
            agg = dict(
                conn.execute(
                    f"""
                    SELECT COUNT(*) AS total_baris,
                           MIN(ts_efektif) AS waktu_pertama,
                           MAX(ts_efektif) AS waktu_terakhir
                    FROM kejadian
                    {where_sql}
                    """,
                    params,
                ).fetchone()
            )
            agg["rata_nilai"] = None
            agg["rata_latensi_ms"] = None
            rows = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT id, ts_efektif, ts_terima, device_id, tenant, subtopik,
                           mode, synthetic, kode_kejadian, tingkat, pesan, aktif, diakui, msg_id
                    FROM kejadian
                    {where_sql}
                    ORDER BY ts_efektif DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    [*params, limit, offset],
                ).fetchall()
            ]

    return {
        "sumber": sumber,
        "total": int(agg["total_baris"] or 0),
        "limit": limit,
        "offset": offset,
        "ringkasan": {
            "total_baris": int(agg["total_baris"] or 0),
            "rata_nilai": round(float(agg["rata_nilai"]), 3) if agg.get("rata_nilai") is not None else None,
            "rata_latensi_ms": round(float(agg["rata_latensi_ms"]), 2) if agg.get("rata_latensi_ms") is not None else None,
            "waktu_pertama": agg.get("waktu_pertama"),
            "waktu_terakhir": agg.get("waktu_terakhir"),
        },
        "data": rows,
    }


def create_app(
    db_path: Optional[Path | str] = None,
    mqtt_host: Optional[str] = None,
    mqtt_port: Optional[int] = None,
    firmware_dir: Optional[Path] = None,
    init_on_create: bool = True,
    hasil_dir: Optional[Path] = None,
    dok_dir: Optional[Path] = None,
) -> FastAPI:
    resolved_db = init_db(db_path) if init_on_create else get_db_path(db_path)
    out_hasil_dir = hasil_dir or (ROOT_DIR / "hasil")
    out_dok_dir = dok_dir or (ROOT_DIR / "dok")
    m_host = mqtt_host or os.getenv("MQTT_HOST", "127.0.0.1")
    m_port = mqtt_port or int(os.getenv("MQTT_PORT", "1883"))

    status_state: Dict[str, Any] = {"db_ready": False, "mqtt_started": False, "error": None}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            init_db(resolved_db)
            status_state["db_ready"] = True
        except Exception as exc:
            status_state["error"] = f"DB init gagal: {exc}"
            logger.exception("Gagal inisialisasi DB saat startup: %s", exc)

        ingestor: Optional[MQTTIngestor] = None
        if os.getenv("RUN_INGESTOR_IN_WEB", "false").lower() == "true":
            try:
                ingestor = MQTTIngestor(
                    host=m_host,
                    port=m_port,
                    db_path=resolved_db,
                    username=os.getenv("MQTT_USERNAME"),
                    password=os.getenv("MQTT_PASSWORD"),
                    use_tls=os.getenv("MQTT_USE_TLS", "false").lower() == "true",
                    tenant=os.getenv("MQTT_TENANT", "g02-g12"),
                )
                ingestor.start(wait_timeout=5.0, block_on_connect=False)
                status_state["mqtt_started"] = True
            except Exception as exc:
                status_state["error"] = f"MQTT start gagal: {exc}"
                logger.exception("Gagal menyalakan MQTTIngestor saat startup: %s", exc)
        try:
            yield
        finally:
            if ingestor is not None:
                ingestor.stop()

    app = FastAPI(title="Dasbor Platform IoT Kelas 5C", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/healthz")
    def healthz():
        return {"status": "ok", **status_state}

    @app.get("/", response_class=HTMLResponse)
    def index():
        return (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    # D1 & D2: Daftar perangkat dengan 3 keadaan + versi FW, slot aktif (A/B), & mode dari telemetri
    @app.get("/api/perangkat")
    def api_perangkat():
        with session(resolved_db) as conn:
            rows = conn.execute(
                """
                SELECT p.device_id, p.tenant, p.nama, p.status_koneksi, p.alasan_luring,
                       p.fw_versi_telemetri, p.slot_aktif, p.mode_terakhir,
                       p.terakhir_terlihat, p.ts_ubah_status,
                       (SELECT t.fw_version FROM telemetri t
                        WHERE t.device_id = p.device_id
                        ORDER BY t.ts_efektif DESC, t.id DESC LIMIT 1) AS fw_telemetri_terakhir,
                       (SELECT t.slot_aktif FROM telemetri t
                        WHERE t.device_id = p.device_id
                        ORDER BY t.ts_efektif DESC, t.id DESC LIMIT 1) AS slot_telemetri_terakhir,
                       (SELECT t.mode FROM telemetri t
                        WHERE t.device_id = p.device_id
                        ORDER BY t.ts_efektif DESC, t.id DESC LIMIT 1) AS mode_telemetri_terakhir
                FROM perangkat p
                ORDER BY p.device_id ASC
                """
            ).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                # Pastikan D2 mengambil dari telemetri, bukan dari registri unggahan
                d["fw_versi_aktif"] = d.get("fw_telemetri_terakhir") or d.get("fw_versi_telemetri") or "-"
                d["slot_aktif"] = d.get("slot_telemetri_terakhir") or d.get("slot_aktif") or "A"
                d["mode_aktif"] = d.get("mode_telemetri_terakhir") or d.get("mode_terakhir") or "live"
                items.append(d)
        return {"perangkat": items}

    # D3: Sebaran klasifikasi 6 Gas P2 & riwayat inferensi terbaru per perangkat
    @app.get("/api/telemetri/inferensi")
    def api_inferensi(
        device_id: Optional[str] = Query(default=None),
        rentang: str = Query(default="24h", pattern="^(15m|1h|6h|24h|7d|semua)$"),
        exclude_synthetic: bool = Query(default=True),
        limit: int = Query(default=200, ge=1, le=2000),
    ):
        cutoff = _range_cutoff(rentang)
        clauses = ["subtopik = 'telemetry/inference'"]
        params: list[Any] = []
        if device_id:
            clauses.append("device_id = ?")
            params.append(device_id)
        if cutoff:
            clauses.append("ts_efektif >= ?")
            params.append(cutoff)
        if exclude_synthetic:
            clauses.append("synthetic = 0")

        where_sql = " AND ".join(clauses)
        gas_counts: Dict[int, int] = {k: 0 for k in GAS_CLASSES}
        with session(resolved_db) as conn:
            dist_rows = conn.execute(
                f"""
                SELECT kelas_gas, label_inferensi, COUNT(*) AS jumlah
                FROM telemetri
                WHERE {where_sql}
                GROUP BY kelas_gas, label_inferensi
                """,
                params,
            ).fetchall()
            for dr in dist_rows:
                k_gas = dr["kelas_gas"]
                if k_gas is None:
                    k_gas, _, _ = normalize_gas_classification(dr["label_inferensi"])
                if k_gas in gas_counts:
                    gas_counts[k_gas] += int(dr["jumlah"])

            rows = conn.execute(
                f"""
                SELECT id, device_id, ts_efektif, fw_version, slot_aktif, mode, synthetic,
                       kelas_gas, nama_gas, label_inferensi, nilai_inferensi, skor_kepercayaan,
                       latensi_ms, di_luar_rentang
                FROM telemetri
                WHERE {where_sql}
                ORDER BY ts_efektif DESC, id DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
        data = [dict(r) for r in rows]
        data.reverse()
        sebaran_gas = [
            {"kelas": k, "nama": nama, "label_grafik": f"{k} ({nama})", "jumlah": gas_counts[k]}
            for k, nama in GAS_CLASSES.items()
        ]
        return {"data": data, "jumlah": len(data), "sebaran_gas": sebaran_gas}

    # D4: Kemajuan kampanye OTA & deteksi mandek + riwayat kampanye gagal
    @app.get("/api/ota/ringkasan")
    def api_ota_ringkasan(stall_threshold_s: Optional[int] = Query(default=None, ge=1)):
        return get_ota_overview(stall_threshold_s=stall_threshold_s, db_path=resolved_db)

    # D5: Penghitung kesehatan penerimaan + surat mati
    @app.get("/api/kesehatan/penerimaan")
    def api_kesehatan_penerimaan(exclude_synthetic: bool = Query(default=False)):
        syn_filter = "WHERE synthetic = 0" if exclude_synthetic else ""
        with session(resolved_db) as conn:
            totals = conn.execute(
                f"""
                SELECT COALESCE(SUM(diterima), 0) AS total_diterima,
                       COALESCE(SUM(ditolak), 0) AS total_ditolak,
                       COALESCE(SUM(duplikat), 0) AS total_duplikat
                FROM penghitung_penerimaan
                {syn_filter}
                """
            ).fetchone()
            per_device = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT device_id,
                           SUM(diterima) AS diterima,
                           SUM(ditolak) AS ditolak,
                           SUM(duplikat) AS duplikat
                    FROM penghitung_penerimaan
                    {syn_filter}
                    GROUP BY device_id
                    ORDER BY device_id ASC
                    """
                ).fetchall()
            ]
            per_hour = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT jam_utc,
                           SUM(diterima) AS diterima,
                           SUM(ditolak) AS ditolak,
                           SUM(duplikat) AS duplikat
                    FROM penghitung_penerimaan
                    {syn_filter}
                    GROUP BY jam_utc
                    ORDER BY jam_utc DESC
                    LIMIT 24
                    """
                ).fetchall()
            ]
            dead_letters = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT id, topik, device_id_topik, alasan_penolakan, detail, ukuran_byte, ts_terima
                    FROM surat_mati
                    ORDER BY id DESC
                    LIMIT 50
                    """
                ).fetchall()
            ]

        tot = dict(totals)
        total_masuk = tot["total_diterima"] + tot["total_ditolak"] + tot["total_duplikat"]
        laju_tolak = round((tot["total_ditolak"] / total_masuk) * 100.0, 2) if total_masuk > 0 else 0.0
        laju_dup = round((tot["total_duplikat"] / total_masuk) * 100.0, 2) if total_masuk > 0 else 0.0
        return {
            "ringkasan": {
                **tot,
                "total_masuk": total_masuk,
                "laju_penolakan_persen": laju_tolak,
                "laju_duplikat_persen": laju_dup,
            },
            "per_perangkat": per_device,
            "per_jam": list(reversed(per_hour)),
            "surat_mati": dead_letters,
        }

    # D6: Daftar alarm aktif dan riwayatnya
    @app.get("/api/alarm")
    def api_alarm(limit: int = Query(default=100, ge=1, le=500)):
        with session(resolved_db) as conn:
            rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT id, device_id, tenant, ts_efektif, kode_kejadian, tingkat, pesan, aktif, diakui
                    FROM kejadian
                    WHERE subtopik = 'event/alarm'
                    ORDER BY ts_efektif DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            ]
        aktif = [r for r in rows if r["aktif"] == 1 and r["diakui"] == 0]
        return {"alarm_aktif": aktif, "riwayat": rows}

    @app.post("/api/alarm/{alarm_id}/akui")
    def api_akui_alarm(alarm_id: int):
        with session(resolved_db) as conn:
            cur = conn.execute("UPDATE kejadian SET diakui = 1 WHERE id = ? AND subtopik = 'event/alarm'", (alarm_id,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Alarm tidak ditemukan")
        return {"status": "diakui", "id": alarm_id}

    # Registri Firmware & Pembuatan Kampanye OTA
    @app.get("/api/firmware")
    def api_list_firmware():
        return {"firmware": list_firmware(resolved_db)}

    @app.post("/api/firmware/upload")
    async def api_upload_firmware(
        fw_version: str = Form(...),
        fw_version_code: int = Form(...),
        catatan_perubahan: str = Form(""),
        file: UploadFile = File(...),
    ):
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Berkas biner kosong")
        fw = register_firmware(
            fw_version=fw_version,
            fw_version_code=fw_version_code,
            filename=file.filename or "firmware.bin",
            binary_bytes=content,
            catatan_perubahan=catatan_perubahan,
            db_path=resolved_db,
            firmware_dir=firmware_dir,
        )
        return {"firmware": fw}

    @app.post("/api/ota/kampanye")
    def api_buat_kampanye(req: CreateCampaignRequest):
        dispatcher = OTADispatcher(
            mqtt_host=m_host,
            mqtt_port=m_port,
            db_path=resolved_db,
            username=os.getenv("MQTT_USERNAME"),
            password=os.getenv("MQTT_PASSWORD"),
            use_tls=os.getenv("MQTT_USE_TLS", "false").lower() == "true",
        )
        try:
            created = dispatcher.create_campaign(
                firmware_id=req.firmware_id,
                device_id=req.device_id,
                tenant=req.tenant,
                chunk_size_byte=req.chunk_size_byte,
                timeout_unduh_s=req.timeout_unduh_s,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

        if req.kirim_mqtt:
            t = threading.Thread(
                target=dispatcher.publish_campaign,
                args=(created["manifest"], Path(created["firmware"]["path_biner"]), req.rate_limit_ms),
                daemon=True,
            )
            t.start()

        return {"manifest": created["manifest"]}

    # D7: Historical Data (halaman/tab terpisah khusus penelusuran dan ekspor data historis)
    @app.get("/api/historis")
    def api_historis(
        sumber: str = Query(default="telemetri", pattern="^(telemetri|kejadian|surat_mati)$"),
        device_id: Optional[str] = Query(default=None),
        subtopik: Optional[str] = Query(default=None),
        mode: Optional[str] = Query(default=None, pattern="^(|live|replay)$"),
        awal: Optional[str] = Query(default=None),
        akhir: Optional[str] = Query(default=None),
        exclude_synthetic: bool = Query(default=True),
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ):
        return _query_historical(
            db_path=resolved_db,
            sumber=sumber,
            device_id=device_id or None,
            subtopik=subtopik or None,
            mode=mode or None,
            awal=awal,
            akhir=akhir,
            exclude_synthetic=exclude_synthetic,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/historis/ekspor")
    def api_historis_ekspor(
        sumber: str = Query(default="telemetri", pattern="^(telemetri|kejadian|surat_mati)$"),
        device_id: Optional[str] = Query(default=None),
        subtopik: Optional[str] = Query(default=None),
        mode: Optional[str] = Query(default=None, pattern="^(|live|replay)$"),
        awal: Optional[str] = Query(default=None),
        akhir: Optional[str] = Query(default=None),
        exclude_synthetic: bool = Query(default=True),
    ):
        result = _query_historical(
            db_path=resolved_db,
            sumber=sumber,
            device_id=device_id or None,
            subtopik=subtopik or None,
            mode=mode or None,
            awal=awal,
            akhir=akhir,
            exclude_synthetic=exclude_synthetic,
            limit=5000,
            offset=0,
        )
        rows = result["data"]
        buf = io.StringIO()
        if rows:
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        else:
            buf.write("kosong\n")
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="historis_{sumber}.csv"'},
        )

    # Laporan PDF Otomatis (M7) langsung dari dasbor
    @app.get("/api/laporan/status")
    def api_laporan_status():
        stat_path = out_hasil_dir / "stat.json"
        stat_sha_path = out_hasil_dir / "stat.json.sha256"
        pdf_path = out_dok_dir / "laporan.pdf"
        stat_data = json.loads(stat_path.read_text(encoding="utf-8")) if stat_path.exists() else None
        stat_sha = stat_sha_path.read_text(encoding="utf-8").strip().split()[0] if stat_sha_path.exists() else None
        pdf_sha_files = sorted(out_hasil_dir.glob("laporan_*.pdf.sha256"), reverse=True)
        pdf_sha = pdf_sha_files[0].read_text(encoding="utf-8").strip().split()[0] if pdf_sha_files else None
        return {
            "tersedia": pdf_path.exists(),
            "stat_tersedia": stat_path.exists(),
            "stat_sha256": stat_sha,
            "pdf_sha256": pdf_sha,
            "stat": stat_data,
        }

    @app.post("/api/laporan/buat")
    def api_laporan_buat(req: CreateReportRequest):
        now_wib = datetime.now(WIB)
        t_akhir = _normalize_iso_bound(req.akhir) or now_wib.strftime("%Y-%m-%dT23:59:59+07:00")
        t_awal = _normalize_iso_bound(req.awal) or (now_wib - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00+07:00")

        with _REPORT_LOCK:
            try:
                res = run_full_report_chain(
                    awal=t_awal,
                    akhir=t_akhir,
                    db_path=resolved_db,
                    hasil_dir=out_hasil_dir,
                    dok_dir=out_dok_dir,
                    skip_pdf=req.skip_pdf,
                )
            except Exception as exc:
                logger.exception("Gagal membangkitkan laporan otomatis: %s", exc)
                raise HTTPException(status_code=500, detail=f"Gagal membangkitkan laporan: {exc}")

        return {
            "status": "selesai",
            "periode": {"awal": t_awal, "akhir": t_akhir},
            "pdf_tersedia": bool(res.get("pdf_path")),
            "stat_sha256": res.get("stat_sha256"),
            "pdf_sha256": res.get("pdf_sha256"),
            "stat": res.get("stat"),
        }

    @app.get("/api/laporan/unduh/pdf")
    def api_laporan_unduh_pdf():
        pdf_path = out_dok_dir / "laporan.pdf"
        if not pdf_path.exists():
            raise HTTPException(status_code=404, detail="Laporan PDF belum dibuat. Klik 'Bangkitkan Laporan PDF' terlebih dahulu.")
        tag = datetime.now(WIB).strftime("%Y%m%d")
        return FileResponse(
            path=str(pdf_path),
            media_type="application/pdf",
            filename=f"laporan_5c_{tag}.pdf",
        )

    @app.get("/api/laporan/unduh/stat")
    def api_laporan_unduh_stat():
        stat_path = out_hasil_dir / "stat.json"
        if not stat_path.exists():
            raise HTTPException(status_code=404, detail="stat.json belum tersedia.")
        return FileResponse(
            path=str(stat_path),
            media_type="application/json",
            filename="stat.json",
        )

    @app.get("/api/laporan/unduh/zip")
    def api_laporan_unduh_zip():
        if not (out_hasil_dir / "stat.json").exists():
            raise HTTPException(status_code=404, detail="Belum ada artefak laporan yang dibangkitkan.")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for folder_name, base_dir in (("hasil", out_hasil_dir), ("dok", out_dok_dir)):
                if not base_dir.exists():
                    continue
                for fpath in sorted(base_dir.rglob("*")):
                    if fpath.is_file():
                        rel = fpath.relative_to(base_dir).as_posix()
                        zf.write(fpath, f"{folder_name}/{rel}")
            nilai_tex = ROOT_DIR / "laporan_otomatis" / "templat" / "nilai.tex"
            if nilai_tex.exists():
                zf.write(nilai_tex, "laporan_otomatis/templat/nilai.tex")

        tag = datetime.now(WIB).strftime("%Y%m%d_%H%M")
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="paket_laporan_5c_{tag}.zip"'},
        )

    return app


app = create_app(init_on_create=False)
