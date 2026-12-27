# FrostBox til Home Assistant

![FrostBox-logo](https://raw.githubusercontent.com/Danish-Dynamite/FrostBox-Home-Assistant/v1.0.1/custom_components/frostbox/brand/logo.png)

[Åbn FrostBox i Home Assistant Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Danish-Dynamite&repository=FrostBox-Home-Assistant&category=integration)

FrostBox er datakilden for fryser, skab, køleskab og indkøb. Home Assistant henter via et udgående HTTPS-kald hvert minut og genindlæser efter gemte ændringer.

## Installation

Du skal være ejer af en Firebase-synkroniseret FrostBox Pro-husstand og have administratoradgang i Home Assistant. Brug en version af FrostBox, der har forbindelsessiden under **Konto → Integrationer**.

1. Åbn **Indstillinger → Marketplace** i Home Assistant 2026.11 eller nyere. Vælg **Tilføj fra link**, indsæt `https://github.com/Danish-Dynamite/FrostBox-Home-Assistant`, og installér FrostBox. Tilslut din GitHub-konto, hvis Marketplace beder om det. Se [Home Assistant Marketplace](https://www.home-assistant.io/integrations/marketplace/).
2. Åbn **Konto → Integrationer → Forbind FrostBox med Home Assistant** i FrostBox. Vælg rettigheder, og kopiér API-adressen og forbindelsesnøglen.
3. I Home Assistant vælger du **Indstillinger → Enheder og tjenester → Tilføj integration → FrostBox**. Indtast API-adressen og forbindelsesnøglen.
4. Genindlæs Home Assistant i browseren, og tilføj et manuelt dashboardkort med YAML-koden nedenfor. Home Assistant indlæser kortets JavaScript fra integrationen.
5. Tilføj et almindeligt Home Assistant-huskelistekort, og vælg en FrostBox-liste. Gentag for de lister, du vil vise.

```yaml
type: custom:frostbox-inventory
```

Hvis Home Assistant har flere FrostBox-husstande, angiv `config_entry_id` på kortet. Værdien findes som attribut på den relevante sensor for sidste synkronisering.

Ved manuel installation kopierer du hele `custom_components/frostbox` til `config/custom_components/frostbox` i Home Assistant og genstarter. Fortsæt derefter med tilslutningen i trin 2.

## Betjening og adgang

- Lagerkortet kan søge på navn, placering og stregkode. Vælg et produktmatch eller indtast en manuel vare. Ved udtagning bruges den valgte varelinje og dens viste version.
- Handlingen `frostbox.add_inventory` lægger en vare på lager. `frostbox.remove_inventory` tager et antal fra en varelinje. Begge kan returnere den gemte beholdning og modtage et `request_id`. Genbrug samme id ved gentagelse af samme handling efter et timeout.
- Skrivehandlinger på lagerkortet kræver en Home Assistant-administrator. Indkøbslister følger Home Assistants entitetsadgang og den rettighed, ejeren gav nøglen. Brug en Home Assistant-konto med læseadgang til fællesskærme, der kun skal vise oplysninger. Hvis hele instansen kun skal vise FrostBox, vælg en FrostBox-nøgle med læserettigheder.
- FrostBox opbevarer én aktiv nøgle pr. husstand. En ny nøgle afløser den forrige. Vælg **Tilbagekald adgangen** i FrostBox for at lukke forbindelsen. Nøglen indtastes i Home Assistants integrationsopsætning.
- Afkrydsning markerer varen som købt. Brug **Læg på lager**, når varen er lagt i fryser, skab eller køleskab. Redigering af varenavne på indkøbslisten foregår i FrostBox.
- FrostBox-appens **Historik → Home Assistant-historik** viser de seneste 200 lagerhandlinger fra Home Assistant med aktør, tidspunkt og eventuel årsag. Reserverede mængder tilgås via FrostBox.
- Kalenderdatoerne følger dansk tid. Placeringer og lister, der kun findes på en usynkroniseret telefon, bliver tilgængelige, når ejeren opretter forbindelsen fra telefonen, eller når der synkroniseres varer på dem.

## Lokal backendtest

For backendudvikling skal Firebase-funktionerne `manageHomeAssistantConnection` og `frostBoxHomeAssistantApi` samt Firestore-reglerne udrulles til det samme testprojekt, som appen bruger. Kontrollér ændringerne i `firestore.rules`, da en udrulning erstatter projektets samlede regelsæt.

Kør fra FrostBox-appens projektrod med Node.js, Firebase CLI og de lokale emulatorer.

```powershell
npm --prefix functions run build
firebase emulators:exec --project demo-frostbox-home-assistant --only firestore,auth,functions "node functions/test/home_assistant_emulator.cjs"
```
