"""Version en ligne de la demo, protegee par mot de passe.

    DEMO_PASSWORD=... python build_demo_locked.py [outputs/carte_et_simulation.html] [dossier_de_sortie]

La page (qui contient des donnees issues des mesures confidentielles) est compressee puis chiffree
en AES-256-GCM, avec une cle derivee du mot de passe (PBKDF2-SHA256, 600 000 iterations).
Le fichier publie ne contient que ce bloc chiffre et un petit formulaire : sans le mot de passe,
le contenu est illisible. Le navigateur dechiffre la page localement (Web Crypto), rien n'est envoye.
Le mot de passe n'est pas dans ce script : il est passe par la variable d'environnement DEMO_PASSWORD.
"""
import base64
import gzip
import os
import secrets
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITER = 600_000

LOCK = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Métro de Pau · démo protégée</title>
<style>
:root{color-scheme:dark}
html,body{margin:0;height:100%;background:#0b0b0b;color:#efefef;font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
body{display:grid;place-items:center;background:radial-gradient(1200px 600px at 50% -10%,rgba(51,140,237,.18),transparent 60%),#0b0b0b}
.card{width:min(420px,calc(100vw - 32px));padding:30px 28px 24px;border-radius:18px;background:#161616;border:1px solid rgba(255,255,255,.09);box-shadow:0 20px 60px rgba(0,0,0,.5)}
.ic{width:52px;height:52px;border-radius:14px;display:grid;place-items:center;background:rgba(255,193,69,.14);color:#ffc145;margin-bottom:16px}
h1{margin:0 0 6px;font-size:20px;font-weight:650}
p{margin:0 0 18px;color:#a3a3a3;font-size:13.5px;line-height:1.5}
label{display:block;font-size:12px;color:#a3a3a3;margin-bottom:6px}
.row{display:flex;gap:8px}
input{flex:1;min-width:0;font:inherit;font-size:15px;padding:11px 12px;border-radius:10px;border:1px solid rgba(255,255,255,.14);background:#0f0f0f;color:#fff;outline:none}
input:focus{border-color:#338ced;box-shadow:0 0 0 3px rgba(51,140,237,.25)}
button{font:inherit;font-weight:650;font-size:14px;padding:0 18px;border-radius:10px;border:0;background:#338ced;color:#fff;cursor:pointer}
button:disabled{opacity:.6;cursor:wait}
.err{min-height:18px;margin-top:10px;font-size:12.5px;color:#ff6b6b}
.ft{margin-top:14px;font-size:11.5px;color:#7a7a7a;line-height:1.45}
</style></head><body>
<form class="card" id="f" autocomplete="off">
 <div class="ic" aria-hidden="true"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></div>
 <h1>Démo protégée</h1>
 <p>Métro de Pau · vibrations des moteurs. Carte détaillée, mode simulation des essais et note de synthèse. Le mot de passe est dans le README du dépôt.</p>
 <label for="pw">Mot de passe</label>
 <div class="row"><input id="pw" type="password" required autofocus aria-describedby="err"><button id="go" type="submit">Ouvrir</button></div>
 <div class="err" id="err" role="alert"></div>
 <div class="ft">Le contenu est chiffré (AES-256). Il est déchiffré dans votre navigateur ; rien n’est envoyé. Connexion internet requise pour les fonds de carte.</div>
</form>
<script>
const P = {salt: "__SALT__", iv: "__IV__", it: __ITER__, data: "__DATA__"};
const b64 = s => fetch('data:application/octet-stream;base64,' + s).then(r => r.arrayBuffer());
async function openDemo(pw) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']);
  const key = await crypto.subtle.deriveKey({name: 'PBKDF2', salt: await b64(P.salt), iterations: P.it, hash: 'SHA-256'},
    base, {name: 'AES-GCM', length: 256}, false, ['decrypt']);
  const plain = await crypto.subtle.decrypt({name: 'AES-GCM', iv: await b64(P.iv)}, key, await b64(P.data));
  const html = await new Response(new Blob([plain]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
  try { sessionStorage.setItem('demoPw', pw); } catch (e) {}
  document.open(); document.write(html); document.close();
}
const f = document.getElementById('f'), go = document.getElementById('go'), err = document.getElementById('err');
f.onsubmit = async e => {
  e.preventDefault(); go.disabled = true; err.textContent = 'Déchiffrement…';
  try { await openDemo(document.getElementById('pw').value); }
  catch (x) { err.textContent = 'Mot de passe incorrect.'; go.disabled = false; document.getElementById('pw').select(); }
};
let saved = null; try { saved = sessionStorage.getItem('demoPw'); } catch (e) {}
if (saved) openDemo(saved).catch(() => { try { sessionStorage.removeItem('demoPw'); } catch (e) {} });
</script>
</body></html>
"""


def build(src: str, out_dir: str, password: str) -> str:
    raw = open(src, "rb").read()
    salt, iv = secrets.token_bytes(16), secrets.token_bytes(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(password.encode("utf-8"))
    ct = AESGCM(key).encrypt(iv, gzip.compress(raw, 9), None)
    e = lambda b: base64.b64encode(b).decode("ascii")
    html = (LOCK.replace("__SALT__", e(salt)).replace("__IV__", e(iv)).replace("__ITER__", str(ITER))
            .replace("__DATA__", e(ct)))
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    open(os.path.join(out_dir, ".nojekyll"), "w").close()
    return out


if __name__ == "__main__":
    pw = os.environ.get("DEMO_PASSWORD")
    if not pw:
        raise SystemExit("Definir DEMO_PASSWORD (le mot de passe de la demo).")
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join("outputs", "carte_et_simulation.html")
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join("outputs", "demo_en_ligne")
    out = build(src, out_dir, pw)
    print(out, f"{os.path.getsize(out) / 1e6:.1f} Mo")
