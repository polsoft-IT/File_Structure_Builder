# File Structure Builder

[English version](README.md)

![File Structure Builder — główne okno z drzewem struktury, podglądem ASCII i edytorem zawartości pliku](pic.png)

> Projektuj struktury plików wizualnie, zapisuj je jako szablony i twórz gotowe projekty jednym kliknięciem.

**File Structure Builder** to desktopowe narzędzie dla programistów, twórców narzędzi, zespołów i osób pracujących z powtarzalnymi strukturami katalogów. Zamiast ręcznie tworzyć foldery, pliki i pliki konfiguracyjne, budujesz strukturę w przejrzystym edytorze drzewa, sprawdzasz podgląd i generujesz ją na dysku lub eksportujesz do wielu formatów.

Aplikacja działa lokalnie, nie wymaga konta i może być uruchamiana jako pojedynczy portable `.exe`.

## Dlaczego warto

- **Mniej pracy ręcznej** - twórz całe szkielety projektów bez wielokrotnego klikania w Eksploratorze.
- **Pełna kontrola nad strukturą** - foldery, pliki, zawartość, opisy, kolory i ikony w jednym miejscu.
- **Bezpieczne generowanie** - walidacja struktury i ochrona przed nieprawidłowymi ścieżkami.
- **Szybkie prototypowanie** - gotowe presety dla popularnych typów projektów.
- **Powtarzalny workflow** - zapisuj własne szablony i używaj ich ponownie.
- **Praca offline** - dane i ustawienia pozostają na komputerze użytkownika.
- **Elastyczny eksport** - JSON, TXT, YAML, XML oraz gotowy skrypt BAT.
- **GUI i CLI** - wygodny edytor dla człowieka oraz automatyzacja dla skryptów i pipeline'ów.
- **Portable Windows** - pojedynczy plik wykonywalny bez instalowania Pythona na komputerze docelowym.

## Najważniejsze funkcje

### Wizualny edytor drzewa
- Dodawanie folderów i plików z szybkiego pola lub dialogu.
- Zmiana nazw, usuwanie, duplikowanie oraz przenoszenie elementów.
- Przeciąganie elementów w drzewie metodą drag and drop.
- Edycja zawartości plików wbudowanym edytorem.
- Podgląd struktury jako drzewa ASCII.
- Filtrowanie po nazwie, opisie i zawartości.
- Rozwijanie i zwijanie całego drzewa.
- Pasek narzędzi z najczęstszymi operacjami: Dodaj, Zmień nazwę, Usuń, Góra, Dół, Wyczyść.
- Statystyki struktury: liczba folderów, plików, poziomów zagnieżdżenia, liczba węzłów z opisem, liczba znaków zawartości oraz lista używanych zmiennych szablonu.

### Notatnik
Wbudowany notatnik z wieloma kartami do zapisywania uwag obok projektowanej struktury:

- wiele niezależnych kart, które można dodawać, zmieniać nazwy, duplikować, zamykać i przeciągać,
- automatyczny zapis treści i nazw kart między uruchomieniami aplikacji,
- wyszukiwanie tekstu w bieżącej karcie z zawijaniem od początku,
- zapis wszystkich kart do jednego pliku TXT,
- wczytanie pliku TXT lub MD jako nowej karty.

### Organizacja i czytelność

- Opisy i tagi dla folderów oraz plików.
- Indywidualny kolor i ikona dla każdego węzła.
- Sortowanie całego drzewa po typie i nazwie albo tylko po nazwie.
- Ukrywanie wybranych elementów, wszystkich folderów lub wszystkich plików.
- Cofanie i ponawianie zmian.
- Motyw ciemny i jasny.

### Zapis i wymiana danych

Obsługiwane formaty struktur:

- `JSON` - pełny format do przechowywania metadanych i zawartości.
- `TXT` - czytelny, wcięty zapis tekstowy.
- `YAML` - wygodny dla konfiguracji i pracy zespołowej.
- `XML` - format do integracji z innymi narzędziami.
- `BAT` - gotowy skrypt Windows tworzący strukturę na dysku.

Dodatkowo możesz:

- automatycznie rozpoznać format przy otwieraniu pliku,
- eksportować pojedynczy węzeł lub zaznaczone poddrzewa do JSON,
- importować węzeł z pliku JSON,
- kopiować ścieżkę lub poddrzewo jako JSON,
- wklejać węzły bezpośrednio ze schowka,
- tworzyć na dysku tylko zaznaczone poddrzewo, bez pozostałej części struktury.

### Szablony i presety

Menedżer szablonów pozwala zapisywać, ładować, zmieniać nazwy i usuwać własne struktury. Dostępne są również presety startowe:

- HTML website
- Flask app
- React app
- Vue app
- Go CLI app
- Rust CLI app
- C++ CMake app
- Python CLI app
- Node.js app
- Django app
- Python module
- Mini game
- Application
- FastAPI service
- Next.js app
- Vite frontend
- Python package
- Docker service
- GitHub Actions project

Szablony obsługują zmienne w formacie `{{nazwa_zmiennej}}`, dzięki czemu jedna definicja może służyć do tworzenia wielu projektów.

### Walidacja i generowanie

Przed utworzeniem projektu możesz:

- sprawdzić poprawność struktury,
- wykryć brakujące zmienne,
- podejrzeć plan generowania,
- wygenerować tylko zaznaczone poddrzewo,
- uruchomić dodatkowe polecenia po generowaniu,
- zainicjalizować repozytorium Git,
- wykonać próbę typu dry run bez tworzenia plików.

### Języki

Interfejs można przełączać między językami z menu **🌐 Języki** na pasku menu. Menu, pasek narzędzi, tytuły paneli, zakładki i pasek statusu aktualizują się natychmiast, a wybór jest zapamiętywany między sesjami.

Paczki językowe znajdują się w folderze `langs/` jako pliki JSON w kodowaniu UTF-8 — po jednym na język (angielski, polski, niemiecki, hiszpański, francuski). Kluczem wyszukiwania jest angielski tekst źródłowy, więc każdy jeszcze nieprzetłumaczony napis automatycznie wraca do angielskiego. Dodanie nowego języka sprowadza się do wrzucenia kolejnego pliku `xx.json` do folderu `langs/`.

## Szybki start

### Uruchomienie z kodu źródłowego

Wymagany jest Python 3.10+ oraz Windows z PyQt6.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python file_structure_builder.py
```

Jeśli używasz PowerShella i polityka wykonywania skryptów blokuje aktywację środowiska:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### Uruchomienie portable

Po zbudowaniu aplikacji wystarczy skopiować jeden plik:

```text
dist_portable\FileStructureBuilder.exe
```

Na komputerze docelowym nie trzeba instalować Pythona ani bibliotek projektu.

## Generator CLI

Generator konsolowy znajduje się w `fsb_cli.py`.

Wyświetlenie dostępnych presetów:

```powershell
python fsb_cli.py list-presets
```

Wygenerowanie projektu z presetu:

```powershell
python fsb_cli.py generate `
  --preset python-cli `
  --output .\DemoProject `
  --set project_name=DemoProject
```

Walidacja presetu:

```powershell
python fsb_cli.py validate `
  --preset react `
  --set project_name=DemoReactApp
```

Podgląd planu bez tworzenia plików:

```powershell
python fsb_cli.py generate `
  --preset html `
  --output .\DemoWebsite `
  --set project_name=DemoWebsite `
  --dry-run
```

Zmienne można również wczytać z pliku JSON:

```json
{
  "project_name": "MyProject",
  "module_name": "core",
  "class_name": "CoreService"
}
```

```powershell
python fsb_cli.py generate `
  --preset module `
  --output .\MyProject `
  --variables-file .\variables.json
```

Przydatne opcje CLI:

- `--set NAME=VALUE` - ustawienie zmiennej, opcję można powtarzać,
- `--variables-file FILE` - wczytanie zmiennych z JSON,
- `--dry-run` - podgląd ścieżek bez zapisu,
- `--force` - zezwolenie na generowanie do niepustego katalogu,
- `--git-init` - wykonanie `git init` w katalogu wynikowym,
- `--post COMMAND` - polecenie uruchamiane po generowaniu,
- `variables --preset NAME` - lista zmiennych wymaganych przez preset,
- `validate` - walidacja bez generowania plików.

## Skróty klawiaturowe

| Skrót | Działanie |
| --- | --- |
| `Ins` | Dodaj węzeł |
| `F2` | Zmień nazwę |
| `Del` | Usuń węzeł |
| `Ctrl+D` | Duplikuj węzeł |
| `Ctrl+S` | Zapisz jako JSON |
| `Ctrl+O` | Otwórz JSON |
| `Ctrl+Shift+O` | Otwórz i wykryj format |
| `Ctrl+T` | Zapisz jako TXT |
| `Ctrl+Shift+Y` | Zapisz jako YAML |
| `Ctrl+B` | Eksportuj BAT |
| `Ctrl+W` | Wyczyść strukturę |
| `Ctrl+Z` | Cofnij |
| `Ctrl+F` | Znajdź węzeł |
| `Ctrl+Return` | Utwórz strukturę na dysku |
| `Ctrl+Up` / `Ctrl+Down` | Przenieś węzeł góra/dół |
| `Ctrl+Shift+A` | Zmień kolor i ikonę |
| `Ctrl+Shift+T` | Otwórz menedżer szablonów |
| `Ctrl+Shift+C` | Kopiuj ścieżkę węzła |
| `Ctrl+Alt+V` | Wklej węzeł z JSON |
| `F5` | Odśwież podgląd |
| `Alt+F4` | Zamknij aplikację |

> **Uwaga:** `Ctrl+Y` jest zarezerwowany dla „Ponów", dlatego YAML zapisujemy skrótem `Ctrl+Shift+Y`.

## Budowanie aplikacji
Wszystkie pliki budowania znajdują się w katalogu `builder/`. Każdy skrypt sam przechodzi do katalogu głównego projektu (czyli do folderu nadrzędnego własnej lokalizacji), instaluje zależności z `requirements-build.txt` i zapisuje wynik w katalogu głównym projektu — można go więc uruchomić z dowolnego miejsca.

Wymagania: zależności programistyczne z `requirements-build.txt`.

### Portable one-file EXE
```bat
builder\build_exe_portable.bat
```

Wynik:

```text
dist_portable\FileStructureBuilder.exe
```

### Wersja katalogowa, szybszy start
```bat
builder\build_exe_fast.bat
```

Wynik znajduje się w:

```text
dist_fast\FileStructureBuilder\FileStructureBuilder.exe
```

### Wersja one-file domyślna
```bat
builder\build_exe.bat
```

Wynik:

```text
dist\FileStructureBuilder.exe
```

Skrypt `builder/build_exe.ps1` to odpowiednik `build_exe.bat` dla PowerShella:

```powershell
.\builder\build_exe.ps1
```

Do budowania używany jest PyInstaller oraz pliki spec w `builder/`: `file_structure_builder.spec` (one-file) i `file_structure_builder_fast.spec` (wersja katalogowa). Metadane wersji pochodzą z `builder/file_structure_builder_version.txt`. Opcjonalny plik `icon.ico` w katalogu głównym projektu zostanie dołączony automatycznie.

### Układ plików budowania
```text
builder/
├─ build_exe.bat                   budowanie one-file
├─ build_exe.ps1                   budowanie one-file (PowerShell)
├─ build_exe_fast.bat              budowanie katalogowe
├─ build_exe_portable.bat          budowanie portable one-file
├─ file_structure_builder.spec     spec PyInstaller, one-file
├─ file_structure_builder_fast.spec spec PyInstaller, katalogowy
└─ file_structure_builder_version.txt  metadane wersji Windows
```

## Testy

Testy korzystają z PyQt6 w trybie offscreen, więc nie wymagają otwartego ekranu. Uruchomienie wszystkich testów:

```powershell
.\.venv\Scripts\python.exe -m pytest test_file_structure_builder.py -v
```

lub bez pytest:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Sprawdzenie składni:

```powershell
.\.venv\Scripts\python.exe -m py_compile file_structure_builder.py fsb_cli.py fsb_core.py fsb_i18n.py
```

> Test `test_post_generation_command_runs_in_output_directory` uruchamia polecenie `python ...`, więc wymaga, aby `python` był dostępny w zmiennej `PATH` (np. po aktywacji `.venv`).

## Wymagania

- Windows 10 lub nowszy,
- Python 3.10+ przy uruchamianiu ze źródeł,
- PyQt6,
- PyYAML dla obsługi YAML,
- PyInstaller tylko do budowania pliku wykonywalnego.

## Prywatność i bezpieczeństwo

- Aplikacja nie wymaga logowania ani połączenia z serwerem.
- Pliki są odczytywane i zapisywane lokalnie.
- Generator odrzuca niebezpieczne nazwy ścieżek, takie jak `..`, ścieżki absolutne oraz ścieżki zawierające separatory.
- Operacje tworzenia na dysku wymagają jawnego uruchomienia przez użytkownika.
- Polecenia `--post` są wykonywane lokalnie na życzenie użytkownika i powinny pochodzić z zaufanego źródła.

## Informacje o programie

**File Structure Builder v1.5.0**<br>
Autor: Sebastian Januchowski<br>
polsoft.ITS Dev<br>
Email: [polsoft.its@mail.com](mailto:polsoft.its@mail.com)<br>
GitHub: [polsoft-it](https://github.com/polsoft-it)

## Licencja

Projekt udostępniany na [licencji MIT](LICENSE).<br>
Copyright (c) 2026 Sebastian Januchowski (polsoft.ITS).

---

## Motyw ciemny

To samo środowisko pracy z włączonym motywem ciemnym (`Widok → Motyw → Dark`):

![File Structure Builder — główne okno w motywie ciemnym](pic1.png)
