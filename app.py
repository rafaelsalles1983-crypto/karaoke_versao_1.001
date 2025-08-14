import os
import json
import re
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, jsonify
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "chave_secreta"
UPLOAD_FOLDER = "static/audio"
ALLOWED_AUDIO_EXTENSIONS = {"mp3"}
MUSICAS_JSON = "musicas.json"

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_audio_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_AUDIO_EXTENSIONS

def lrc_para_json(lrc_texto):
    linhas = lrc_texto.splitlines()
    resultado = []
    padrao = re.compile(r'\[(\d{2}):(\d{2})(?:\.(\d{2,3}))?\](.*)')
    for linha in linhas:
        m = padrao.match(linha)
        if m:
            minutos = int(m.group(1))
            segundos = int(m.group(2))
            ms = m.group(3)
            if ms is None:
                ms = 0
            else:
                ms = int(ms)
            divisor = 1000 if len(m.group(3) or '') == 3 else 100
            tempo = minutos * 60 + segundos + ms / divisor
            texto = m.group(4).strip()
            if texto:
                resultado.append({"tempo": tempo, "texto": texto})
    return resultado

def load_musicas():
    if not os.path.exists(MUSICAS_JSON):
        return []
    with open(MUSICAS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)

def save_musicas(musicas):
    with open(MUSICAS_JSON, "w", encoding="utf-8") as f:
        json.dump(musicas, f, indent=2, ensure_ascii=False)

@app.route("/")
def index():
    musicas = load_musicas()
    top_musicas = sorted(musicas, key=lambda m: m.get("acessos", 0), reverse=True)[:10]
    destaques = sorted(musicas, key=lambda m: m.get("id", 0), reverse=True)[:3]  # 3 mais recentes
    return render_template("index.html", top_musicas=top_musicas, destaques=destaques)

@app.route("/api/musica/<int:id>")
def api_musica(id):
    musicas = load_musicas()
    musica = next((m for m in musicas if m["id"] == id), None)
    if not musica:
        return jsonify({"error": "Música não encontrada"}), 404
    
    data = {
        "id": musica["id"],
        "titulo": musica["titulo"],
        "artista": musica["artista"],
        "audio_url": musica["audio_url"],
        "letra": musica.get("letra", [])
    }
    return jsonify(data)

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("username") == "admin" and request.form.get("password") == "senha123":
            session["logged_in"] = True
            return redirect(url_for("admin_panel"))
        else:
            flash("Usuário ou senha incorretos.")
    return render_template("admin_login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("logged_in", None)
    return redirect(url_for("admin_login"))

@app.route("/admin/panel", methods=["GET", "POST"])
def admin_panel():
    if not session.get("logged_in"):
        return redirect(url_for("admin_login"))

    musicas = load_musicas()

    if request.method == "POST" and request.form.get("_action") == "create":
        titulo = request.form.get("titulo")
        artista = request.form.get("artista")
        letra_json = request.form.get("letra_json")
        lrc_text = request.form.get("lrc_text")
        audio_file = request.files.get("audio")
        lrc_file = request.files.get("lrc_file")

        if not titulo or not artista or not audio_file:
            flash("Título, artista e áudio são obrigatórios.")
            return redirect(url_for("admin_panel"))

        if not allowed_audio_file(audio_file.filename):
            flash("Arquivo de áudio deve ser MP3.")
            return redirect(url_for("admin_panel"))

        audio_filename = secure_filename(audio_file.filename)
        audio_path = os.path.join(app.config["UPLOAD_FOLDER"], audio_filename)
        audio_file.save(audio_path)

        letra = []
        if lrc_text and lrc_text.strip():
            letra = lrc_para_json(lrc_text)
        elif lrc_file and lrc_file.filename.endswith(".lrc"):
            lrc_text_file = lrc_file.read().decode("utf-8")
            letra = lrc_para_json(lrc_text_file)
        elif letra_json:
            try:
                letra = json.loads(letra_json)
            except Exception:
                flash("Erro ao interpretar JSON da letra.")
                return redirect(url_for("admin_panel"))
        else:
            flash("Letra não fornecida (JSON ou arquivo LRC).")
            return redirect(url_for("admin_panel"))

        new_id = max([m["id"] for m in musicas], default=0) + 1
        nova_musica = {
            "id": new_id,
            "titulo": titulo,
            "artista": artista,
            "letra": letra,
            "audio_url": f"/static/audio/{audio_filename}",
            "acessos": 0
        }
        musicas.append(nova_musica)
        save_musicas(musicas)
        flash("Música cadastrada com sucesso!")
        return redirect(url_for("admin_panel"))

    return render_template("admin_panel.html", musicas=musicas)

@app.route("/admin/delete/<int:id>", methods=["POST"])
def admin_delete(id):
    if not session.get("logged_in"):
        return redirect(url_for("admin_login"))
    musicas = load_musicas()
    musica = next((m for m in musicas if m["id"] == id), None)
    if musica:
        audio_path = musica["audio_url"].lstrip("/")
        if os.path.exists(audio_path):
            os.remove(audio_path)
        musicas = [m for m in musicas if m["id"] != id]
        save_musicas(musicas)
        flash(f'Música "{musica["titulo"]}" removida com sucesso.')
    else:
        flash("Música não encontrada.")
    return redirect(url_for("admin_panel"))

@app.route("/admin/edit/<int:id>", methods=["GET", "POST"])
def admin_edit(id):
    if not session.get("logged_in"):
        return redirect(url_for("admin_login"))

    musicas = load_musicas()
    musica = next((m for m in musicas if m["id"] == id), None)
    if not musica:
        flash("Música não encontrada.")
        return redirect(url_for("admin_panel"))

    if request.method == "POST":
        titulo = request.form.get("titulo")
        artista = request.form.get("artista")
        letra_json = request.form.get("letra_json")
        lrc_text = request.form.get("lrc_text")
        audio_file = request.files.get("audio")
        lrc_file = request.files.get("lrc_file")

        if not titulo or not artista:
            flash("Título e artista são obrigatórios.")
            return redirect(url_for("admin_edit", id=id))

        musica["titulo"] = titulo
        musica["artista"] = artista

        if audio_file and audio_file.filename != "":
            if not allowed_audio_file(audio_file.filename):
                flash("Arquivo de áudio deve ser MP3.")
                return redirect(url_for("admin_edit", id=id))
            audio_filename = secure_filename(audio_file.filename)
            audio_path = os.path.join(app.config["UPLOAD_FOLDER"], audio_filename)
            audio_file.save(audio_path)
            musica["audio_url"] = f"/static/audio/{audio_filename}"

        letra = []
        if lrc_text and lrc_text.strip():
            letra = lrc_para_json(lrc_text)
        elif lrc_file and lrc_file.filename.endswith(".lrc"):
            lrc_text_file = lrc_file.read().decode("utf-8")
            letra = lrc_para_json(lrc_text_file)
        elif letra_json:
            try:
                letra = json.loads(letra_json)
            except Exception:
                flash("Erro ao interpretar JSON da letra.")
                return redirect(url_for("admin_edit", id=id))
        else:
            letra = musica.get("letra", [])

        musica["letra"] = letra

        save_musicas(musicas)
        flash("Música atualizada com sucesso!")
        return redirect(url_for("admin_panel"))

    lrc_text = json_to_lrc(musica.get("letra", []))
    letra_json = json.dumps(musica.get("letra", []), ensure_ascii=False)

    return render_template("admin_edit.html", musica=musica, lrc_text=lrc_text, letra_json=letra_json)

def json_to_lrc(letra_json):
    linhas = []
    for linha in letra_json:
        tempo = linha.get("tempo", 0)
        texto = linha.get("texto", "")
        minutos = int(tempo // 60)
        segundos = tempo % 60
        timestamp = f"[{minutos:02d}:{segundos:05.2f}]"
        linhas.append(f"{timestamp}{texto}")
    return "\n".join(linhas)

@app.route("/musica/<int:id>")
def mostrar_musica(id):
    musicas = load_musicas()
    musica = next((m for m in musicas if m["id"] == id), None)
    if not musica:
        abort(404)
    musica["acessos"] = musica.get("acessos", 0) + 1
    save_musicas(musicas)
    return render_template("musica.html", musica=musica)

if __name__ == "__main__":
    app.run(host='0.0.0.0', debug=True)
