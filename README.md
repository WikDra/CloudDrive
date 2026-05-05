# CloudDrive

Prosty dysk w przegladarce do trzymania plikow lokalnie. Z tylu siedzi FastAPI, a front jest podany jako zwykly statyczny HTML, CSS i JS.

## Uruchomienie

```bash
pip install -r requirements.txt
python -m app.main
```

Serwer startuje na `http://127.0.0.1:8000`.

## Testy

```bash
pytest
```

Pliki i baza trafiaja do katalogu danych ustawionego przez aplikacje.