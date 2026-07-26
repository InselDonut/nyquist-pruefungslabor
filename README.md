# Nyquist-Prüfungslabor

Das Nyquist-Prüfungslabor ist ein vollständig lokal ausgeführtes Lern- und
Rechenwerkzeug für Aufgaben aus der Regelungstechnik. Es zerlegt eine
Nyquist-Aufgabe in sechs klausurtypische Arbeitsschritte und kann einen
druckbaren, vollständig offline nutzbaren HTML-Bericht erzeugen.

Die Benutzeroberfläche verwendet deutsche Fachbegriffe mit ergänzenden
chinesischen Erklärungen. Es werden keine Eingaben oder Ergebnisse an einen
Server übertragen.

## Funktionsumfang

- direkte Eingabe der offenen Übertragungsfunktion \(G_0(s)\);
- alternative Eingabe von Regler \(G_R(s)\), Strecke \(G_S(s)\) und
  Messeinrichtung \(G_M(s)\);
- symbolische Berechnung von Real- und Imaginärteil;
- Berechnung von Betrag und kontinuierlich entfalteter Phase;
- automatische Bestimmung markanter Stützstellen und Achsenschnittpunkte;
- zwei klausurgerechte Wertetabellen für `Re/Im` und `Betrag/Phase`;
- Nyquist-Diagramm als Klausuransicht oder vollständige Ortskurve;
- Stabilitätsauswertung mit den Größen \(P\), \(N\) und \(Z\);
- Bestimmung kritischer Verstärkungen bei genau einem reellen
  Schleifenverstärkungsparameter;
- Export eines eigenständigen HTML-Berichts ohne externe Ressourcen;
- integrierte Vorlagen für die Klausuren SS25 und WS25/26.

## Voraussetzungen

- Python 3.10 oder neuer;
- Tkinter beziehungsweise **tcl/tk and IDLE**;
- die Pakete aus `requirements.txt`.

Das mitgelieferte Startskript ist für Windows vorgesehen.

## Installation

Repository klonen:

```powershell
git clone https://github.com/InselDonut/nyquist-pruefungslabor.git
cd nyquist-pruefungslabor
```

Abhängigkeiten installieren:

```powershell
py -3 -m pip install -r requirements.txt
```

Alternativ kann das Repository über GitHub als ZIP-Datei heruntergeladen und
entpackt werden.

## Start

Unter Windows kann das Programm per Doppelklick auf
`start_nyquist_exam_tool.cmd` gestartet werden.

Alternativ:

```powershell
py -3 app.py
```

Falls Tkinter fehlt, muss in der Python-Installation die optionale Komponente
**tcl/tk and IDLE** aktiviert werden.

## Bedienung

1. Eine Vorlage (`WS25/26` oder `SS25`) beziehungsweise
   `Eigene Aufgabe` auswählen.
2. Entweder \(G_0(s)\) direkt eingeben oder \(G_R(s)\), \(G_S(s)\) und
   \(G_M(s)\) getrennt angeben.
3. Parameterwerte, Stützfrequenzen und gegebenenfalls ein
   Verstärkungssymbol eintragen.
4. Die gewünschten besonderen Stützstellen auswählen.
5. `Neu berechnen` anklicken.
6. Die Ergebnisse in den sechs getrennten Bereichen auswerten:

   1. Modellierung
   2. Real- und Imaginärteil
   3. Betrag und Phase
   4. Stützstellen
   5. Ortskurve
   6. Nyquist-Auswertung

7. Bei Bedarf einen offline nutzbaren HTML-Bericht exportieren.

## Eingabeformat

- Potenzen: `s^2` oder `s**2`
- Multiplikation: immer mit `*`, beispielsweise `3*K/(s+1)`
- Dezimalzahlen: mit Punkt, beispielsweise `0.3`
- Parametersubstitutionen: `T=0.5, a=2`
- Stützfrequenzen: durch Kommas oder Leerzeichen getrennt

Enthält die Übertragungsfunktion genau einen zu untersuchenden
Schleifenverstärkungsparameter, kann beispielsweise `KR` als
Verstärkungssymbol angegeben werden. Zusätzlich ist ein konkreter positiver
Wert für die grafische Darstellung einzutragen.

## Stützstellen und Wertetabellen

Neben frei eingegebenen Stützfrequenzen können folgende Punkte in die
Klausurtabellen aufgenommen werden:

- \(\omega=0\);
- \(\omega\rightarrow\infty\);
- \(\operatorname{Re}G_0(j\omega)=0\), Schnittpunkt mit der Imaginärachse;
- \(\operatorname{Im}G_0(j\omega)=0\), Schnittpunkt mit der Realachse.

Die Reihenfolge der eingegebenen Frequenzen bleibt erhalten. Symbolische
positive Verstärkungen werden in der Tabelle als Koeffizienten dargestellt,
beispielsweise `−0.050·K_R`.

## Darstellungsmodi

Die Ortskurve besitzt zwei Anzeigemodi:

- **Klausuransicht:** zeigt nur den Zweig für \(\omega\geq0\);
- **vollständige Nyquist-Ansicht:** zeigt die Zweige für positive und negative
  Frequenzen.

Der Darstellungsmodus beeinflusst nur die Abbildung in der Oberfläche und im
HTML-Bericht. Die Stabilitätsentscheidung verwendet immer die vollständige
Nyquist-Kurve.

## Unterstütztes Systemmodell

Die erste Version unterstützt:

- kontinuierliche, lineare SISO-Systeme;
- reelle Koeffizienten;
- streng echte rationale Übertragungsfunktionen;
- Einheitsgegenkopplung;
- das gewöhnliche Nyquist-Kriterium.

Bei Polen auf der imaginären Achse werden die noch bestimmbaren Formeln
ausgegeben. Eine gewöhnliche Nyquist-Stabilitätsaussage wird jedoch
unterdrückt, da dafür eine modifizierte Kontur erforderlich ist.

## Integrierte Klausurvorlagen

### WS25/26

```text
G0(s) = 3*KR/((s+1)*(9*s^2+18*s+1))
```

Die Vorlage ergänzt \(\omega=0\), \(\omega\rightarrow\infty\) und beide
Achsenschnittpunkte. Einige Imaginärteilwerte der veröffentlichten
Musterlösung stimmen nicht mit der angegebenen Übertragungsfunktion überein.
Das Programm weist darauf hin und berechnet alle Werte aus \(G_0(s)\) neu.

### SS25

```text
GR(s) = 2
GS(s) = 1/((s+2)*(s^2+0.3*s+1))
GM(s) = 1
```

Diese Vorlage zeigt standardmäßig nur die acht in der Aufgabenstellung
vorgegebenen Stützfrequenzen.

## Projektstruktur

- `app.py`: grafische Tkinter-Benutzeroberfläche;
- `solver.py`: symbolische Herleitung, numerische Berechnung und
  Nyquist-Auswertung;
- `report.py`: Erzeugung des eigenständigen HTML-Berichts;
- `test_solver.py`: Tests der Berechnungen;
- `test_report.py`: Tests des Berichtexports;
- `start_nyquist_exam_tool.cmd`: Windows-Startskript.

## Tests

Alle automatisierten Tests können im Projektordner ausgeführt werden:

```powershell
python -m unittest discover -v
```

## Datenschutz

Alle Berechnungen werden ausschließlich auf dem lokalen Rechner ausgeführt.
Das Programm benötigt kein Benutzerkonto und lädt weder Übertragungsfunktionen
noch Parameter oder Berichte hoch.

## Lizenz

Dieses Projekt steht unter der [MIT-Lizenz](LICENSE).

Copyright © 2026 InselDonut.
