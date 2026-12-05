"""
PRUEBA: ¿se puede conectar el widget a Microsoft To Do con tu cuenta?
Solo LEE los nombres de tus listas y cuántas tareas pendientes tiene cada una.
No modifica nada. No guarda ningún permiso en disco (al cerrar, se olvida).
"""
import json
import os
import sys
import urllib.request
import urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(BASE, "prueba_todo_resultado.txt")
GRAPH = "https://graph.microsoft.com/v1.0"
# Tasks.ReadWrite: el mismo permiso que usaría el widget (así no hay que volver a autorizar)
SCOPES = ["Tasks.ReadWrite", "User.Read"]

lineas = []


def decir(txt=""):
    print(txt)
    lineas.append(txt)


def get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


EXPLICAR = {
    "AADSTS65001": "La app no tiene el permiso aceptado. Si en el navegador decía "
                   "'Se necesita aprobación del administrador', tu empresa lo bloquea.",
    "AADSTS90094": "Tu empresa exige que un administrador apruebe la app. "
                   "Sin eso no se puede (habría que pedírselo a sistemas).",
    "AADSTS900941": "Tu empresa exige que un administrador apruebe la app.",
    "AADSTS700016": "No se encontró la app: revisá el 'Id. de aplicación (cliente)' "
                    "y el 'Id. de directorio (inquilino)'.",
    "AADSTS50020": "La cuenta con la que entraste no es de esa organización: "
                   "entrá con tu mail del trabajo.",
    "AADSTS7000218": "Falta activar 'Permitir flujos de clientes públicos' = Sí "
                     "(Autenticación, abajo de todo).",
    "AADSTS50011": "Falta la URI de redirección 'http://localhost' en "
                   "Autenticación → Aplicaciones móviles y de escritorio.",
    "AADSTS53003": "Una política de la empresa (acceso condicional) bloquea el inicio de sesión "
                   "desde esta app.",
}


def main():
    try:
        import msal
    except ImportError:
        decir("Falta la librería: corré  prueba_todo.bat  (la instala sola).")
        return

    decir("=== Prueba de conexión con Microsoft To Do ===")
    decir()
    cliente = input("Pegá el 'Id. de aplicación (cliente)': ").strip()
    inquilino = input("Pegá el 'Id. de directorio (inquilino)': ").strip()
    lineas.append("(ids ingresados)")
    if not cliente or not inquilino:
        decir("Faltan los dos ids.")
        return

    decir()
    decir("Se abre el navegador: entrá con tu cuenta del TRABAJO y aceptá los permisos…")
    app = msal.PublicClientApplication(
        cliente, authority=f"https://login.microsoftonline.com/{inquilino}")
    try:
        res = app.acquire_token_interactive(SCOPES, prompt="select_account")
    except Exception as ex:
        decir(f"No se pudo iniciar sesión: {ex}")
        return

    if "access_token" not in res:
        desc = res.get("error_description", "") or ""
        decir()
        decir("✗ NO SE PUDO CONECTAR")
        decir(f"   {res.get('error')}: {desc.splitlines()[0] if desc else ''}")
        for cod, txt in EXPLICAR.items():
            if cod in desc:
                decir()
                decir("   → " + txt)
                break
        return

    token = res["access_token"]
    try:
        yo = get(GRAPH + "/me?$select=displayName,mail,userPrincipalName", token)
        decir()
        decir(f"✓ Conectado como: {yo.get('displayName')}")
        listas = get(GRAPH + "/me/todo/lists", token).get("value", [])
        decir()
        decir(f"✓ Se pueden leer tus listas de To Do ({len(listas)}):")
        for l in listas:
            try:
                pend = get(GRAPH + f"/me/todo/lists/{l['id']}/tasks"
                           "?$filter=status ne 'completed'&$top=100&$select=id", token)
                n = len(pend.get("value", []))
                n = f"{n}+" if pend.get("@odata.nextLink") else str(n)
            except urllib.error.HTTPError as e:
                n = f"no se pudieron leer las tareas (error {e.code})"
            extra = []
            if l.get("isShared"):
                extra.append("compartida")
            if l.get("wellknownListName") not in (None, "none"):
                extra.append(l["wellknownListName"])
            decir(f"   • {l.get('displayName')}  ·  {n} pendientes"
                  + (f"  ({', '.join(extra)})" if extra else ""))
        decir()
        decir("RESULTADO: ¡FUNCIONA! Tu empresa permite conectar el widget a To Do.")
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:400]
        decir()
        decir(f"✗ Se inició sesión pero Microsoft rechazó la lectura (error {e.code}).")
        decir("   " + cuerpo)
    except Exception as ex:
        decir(f"✗ Error: {ex}")


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            with open(SALIDA, "w", encoding="utf-8") as f:
                f.write("\n".join(lineas) + "\n")
            print()
            print(f"(Resultado guardado en {os.path.basename(SALIDA)})")
        except OSError:
            pass
        input("\nEnter para cerrar…")
