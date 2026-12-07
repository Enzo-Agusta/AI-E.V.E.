import socket
from eve_ai import generate_eve_response
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)


def get_local_ip() -> str:
  try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
      s.connect(("8.8.8.8", 80))
      return s.getsockname()[0]
  except OSError:
    return "127.0.0.1"


@app.get("/")
def index():
  return render_template("index.html")


@app.post("/api/eve")
def api_eve():
  payload = request.get_json(silent=True) or {}
  user_input = str(payload.get("text", "")).strip()
  mode = str(payload.get("mode", "INFO")).strip().upper()
  target_lang = str(payload.get("target_lang", "Indonesia")).strip()

  if not user_input:
    return jsonify({"error": "Input teks tidak boleh kosong."}), 400

  result = generate_eve_response(
      user_input=user_input,
      mode=mode,
      target_lang=target_lang,
  )
  return jsonify(result)


if __name__ == "__main__":
  local_ip = get_local_ip()
  print(f"E.V.E. Web aktif di lokal : http://127.0.0.1:5000")
  print(f"Akses dari HP (LAN/Wi-Fi): http://{local_ip}:5000")
  app.run(host="0.0.0.0", port=5000, debug=False)