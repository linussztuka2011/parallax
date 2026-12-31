# Parallax im Alltag (macOS)

Drei Wege, Kopf- und Handtracking außerhalb der Demo zu nutzen. Die Kamerabilder werden auf deinem Mac verarbeitet und nicht hochgeladen.

Du brauchst Python 3 ([python.org](https://www.python.org/downloads/); auf Intel-Macs Version 3.9 bis 3.12) und eine Internetverbindung.

Lade das Projekt herunter und öffne den Ordner. Blockiert macOS beim ersten Doppelklick eine `.command`-Datei, erlaube sie unter **Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen**.

## 1. Den Mac mit der Hand steuern

Doppelklick auf **`mac/start.command`**. Der erste Start installiert alles und dauert einige Minuten.

macOS fragt nach zwei Rechten für das Terminal:

- **Kamera**
- **Bedienungshilfen** (Datenschutz & Sicherheit → Bedienungshilfen). Danach das Terminal ganz beenden und neu starten.

Die Steuerung ist beim Start **aus**.

| Geste | Wirkung |
| --- | --- |
| Offene Hand kurz halten | Steuerung einschalten |
| Faust 1 Sekunde halten | Steuerung ausschalten |
| Hand bewegen (Finger locker) | Mauszeiger bewegen |
| Daumen + Zeigefinger zusammen | Klick. Zweimal schnell = Doppelklick |
| Zusammenhalten und bewegen | Ziehen |
| Daumen + Mittelfinger zusammen | Rechtsklick |
| Zeige- und Mittelfinger hoch (✌️), Hand bewegen | Scrollen |

Zur Sicherheit:

- Bewegst du Maus oder Trackpad, hat das Vorrang.
- Verschwindet die Hand, wird die Maustaste losgelassen. Nach kurzer Zeit geht die Steuerung aus.
- Im Kamerafenster: **Leertaste** ein/aus, **Q** beenden. Ohne Fenster: **Ctrl+C** im Terminal.

Einstellungen (im Terminal):

```sh
mac/start.command --reach 0.4        # weniger Armbewegung nötig
mac/start.command --smoothing 1.0    # schnellerer Zeiger (Standard 0.3, kleiner = ruhiger)
mac/start.command --pinch 0.15       # Klick erst, wenn die Finger noch näher sind (höher = leichter)
mac/start.command --scroll-speed 600 # langsamer scrollen (Standard 900)
mac/start.command --dry-run          # nur anzeigen, nichts steuern
mac/start.command --camera 1         # andere Kamera
```

### Zweite Kamera von der Seite

Eine Kamera von vorne sieht nicht, ob der Daumen den Finger berührt oder nur davor ist. Eine zweite Kamera von der Seite verhindert solche falschen Klicks.

```sh
mac/start.command --side-camera 1    # Nummer ausprobieren: 1, 2, …
```

- Stelle sie seitlich neben die Hand (etwa 90° zur Frontkamera), sodass Daumen und Zeigefinger gut zu sehen sind.
- Im Kamerafenster erscheint ihr Bild unten rechts. Zeigt das große Bild die Seitenansicht, tausche die Nummern: `--camera 1 --side-camera 0`.
- Unten links steht beim Klicken `side: touching`, `side: fingers apart` oder `side: no hand`.
- Sieht sie keine Hand oder liefert kein Bild, zählt nur die Frontkamera.
- iPhone im Gimbal: Tracking/Nachführen ausschalten.

Gesteuert wird nur der Hauptbildschirm. Stütze den Ellbogen auf, sonst wird der Arm schnell müde.

## 2. Eigene 3D-Modelle ansehen

Doppelklick auf **`start-web.command`**. Der 3D-Betrachter öffnet sich im Browser (am besten Chrome).

- Datei hineinziehen: **GLB, GLTF, STL, OBJ**. Bei `.gltf` die zugehörigen Dateien mit auswählen (keine Unterordner).
- **Start camera**: Kopf bewegen, um um das Modell herumzuschauen.
- Pinch oder Faust und bewegen: drehen. Mit beiden Händen: vergrößern und verschieben.
- Unter **Your screen** Bildschirmbreite und Kameraposition eintragen, dann wirkt die Tiefe richtig.

## 3. In eigene Web-Apps einbauen

Beispiel: `examples/web-app.html` (läuft ebenfalls über `start-web.command`). Kopiere den Ordner `lib/` in dein Projekt.

```js
import { createParallax, viewportMm, applyOffAxis, applyCssDepth } from './lib/parallax.js';
import { handPointer } from './lib/hand-pointer.js';

const input = createParallax({ head: true, hands: true });
handPointer(input);                       // Hände klicken, ziehen, scrollen auf deiner Seite
input.on('head', eye => applyCssDepth(element, viewportMm(input.screen, eye)));   // HTML
// oder für Three.js (Einheit mm): applyOffAxis(camera, viewportMm(input.screen, eye));
input.on('grabstart', hand => console.log(hand.x, hand.y));
startButton.onclick = () => input.start();
```

Ereignisse: `head`, `hands`, `move`, `grabstart`, `grabend`, `lost`, `status`.

Grenzen:

- Die Seite muss über `https` oder `localhost` laufen.
- Vom Skript erzeugte Klicks öffnen keine Dateidialoge oder Vollbild.
- Der Handzeiger bedient keine Schieberegler, Auswahllisten oder fremde iframes.
- MediaPipe und die Modelle werden von jsDelivr und Google Cloud Storage geladen.

## Tests

```sh
node --test tests/*.test.mjs
cd mac && .venv/bin/python -m unittest discover -s tests && cd ..
python3 -m pip install playwright && python3 tests/smoke.py && python3 tests/apps.py   # braucht Chrome
```
