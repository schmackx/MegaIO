# Windows-Signatur

Die Releases sind zurzeit **nicht signiert**. Windows zeigt deshalb beim ersten Start „Der Computer wurde durch Windows geschützt“. Eine Signatur braucht ein Code-Signing-Zertifikat, das auf eine geprüfte Person oder Organisation ausgestellt ist. Ein selbst erzeugtes Zertifikat hilft nicht, weil fremde PCs ihm nicht vertrauen.

## Mit eigenem Zertifikat signieren

`packaging\build.ps1` signiert `MegaIO.exe` und die Setup-Datei, wenn die Umgebungsvariable `MEGAIO_CERT` den Fingerabdruck eines Code-Signing-Zertifikats aus deinem Zertifikatspeicher (`Cert:\CurrentUser\My`, auch auf USB-Token) enthält:

```powershell
Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Format-List Subject, Thumbprint
```

```powershell
$env:MEGAIO_CERT = "<Fingerabdruck>"
```

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Ohne die Variable wird wie bisher unsigniert gebaut. Das Deinstallationsprogramm, das Inno Setup erzeugt, wird dabei nicht signiert. Zertifikat, Passwort oder Token gehören nie ins Repository.

## Kostenlos für Open Source: SignPath Foundation

[SignPath Foundation](https://signpath.org/) signiert Open-Source-Projekte kostenlos. Stand 5. Dezember 2026, bitte vor dem Antrag auf <https://signpath.org/terms> nachlesen:

- OSI-anerkannte Lizenz (MIT passt) und keine proprietären Bestandteile
- Das Projekt ist öffentlich, wird gepflegt, hat bereits ein Release in der zu signierenden Form und eine beschriebene Funktion
- SignPath prüft auch den Ruf des Projekts. Eine feste Schwelle ist nicht genannt; ein ganz neues Projekt kann abgelehnt werden
- Die Datei muss automatisch und nachprüfbar aus dem Repository gebaut werden (z. B. GitHub Actions). **Das fehlt hier noch.**
- Zwei-Faktor-Anmeldung bei GitHub und SignPath
- Jede Signatur muss von Hand freigegeben werden
- Als Herausgeber steht **SignPath Foundation** im Zertifikat, nicht dein Name

### Reihenfolge

1. Repository öffentlich stellen und das erste Release anlegen.
2. Zwei-Faktor-Anmeldung bei GitHub einschalten.
3. Antrag auf <https://signpath.org/apply> stellen.
4. Nach der Zusage: automatischen Build einrichten und SignPath darin einbinden.
5. In README und Release-Seite einen Abschnitt **„Code signing policy“** ergänzen. Er enthält den Satz „Free code signing provided by SignPath.io, certificate by SignPath Foundation“, die Rollen (wer prüft, wer freigibt) und eine Aussage zum Datenschutz, etwa: Das Programm überträgt keine Daten an andere Systeme im Netz.

Den Satz aus Punkt 5 erst veröffentlichen, wenn SignPath zugesagt hat.
