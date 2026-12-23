import paho.mqtt.client as mqtt

env = dict(l.strip().split("=", 1) for l in open(".env", encoding="utf-8-sig")
           if "=" in l and not l.lstrip().startswith("#"))

def on_connect(c, u, flags, rc, props):
    print("Koneksi:", rc)
    c.subscribe("iot5/#")

def on_subscribe(c, u, mid, codes, props):
    print("Subscribe:", [str(x) for x in codes])

def on_message(c, u, m):
    print(m.topic, m.payload[:200])

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="cek_pesan_laptop")
c.username_pw_set(env["MQTT_USERNAME"], env["MQTT_PASSWORD"])
c.tls_set()
c.on_connect, c.on_subscribe, c.on_message = on_connect, on_subscribe, on_message
c.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]), 60)
c.loop_forever()