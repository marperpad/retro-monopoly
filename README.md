# Retro Monopoly

Juego de Monopoly multijugador en tiempo real para la retrospectiva del equipo. Backend en Python (FastAPI + WebSockets) y frontend en HTML, CSS y JavaScript.

## Requisitos

- Python 3.12

## Ejecución local

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Abre http://localhost:8000.

## Tests

```powershell
pytest
```

## Despliegue en Render

1. Sube el proyecto a un repositorio de GitHub.
2. En Render, crea un nuevo **Blueprint** y selecciona el repositorio. Render lee `render.yaml`.
3. Comandos usados:
   - Build: `pip install -r requirements.txt`
   - Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Health check: `GET /health` (debe existir en `app/main.py`).

### Limitaciones

- Las partidas viven en memoria. Usa una sola instancia.
- En el plan gratuito el servicio se duerme tras un periodo de inactividad y se pierden las partidas en curso.
- Render usa `PYTHON_VERSION` (definida en `render.yaml`) y no lee `runtime.txt`. Este último se conserva como referencia.

## Estructura

```
app/        Backend: lógica del juego, salas, retro y esquemas
static/     CSS, JavaScript e imágenes
templates/  Plantillas HTML
tests/      Pruebas
```
