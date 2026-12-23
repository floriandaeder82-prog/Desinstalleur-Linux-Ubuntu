<p align="center">
  <img src="paquet/usr/share/icons/hicolor/scalable/apps/desinstalleur-linux-ubuntu.svg" alt="" width="82" height="82">
</p>
<h1 align="center">Désinstalleur Linux Ubuntu</h1>
<p align="center">Retrouvez vos applications par leur icône et désinstallez-les sans ouvrir le terminal.</p>
<p align="center">
  <strong><a href="https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/raw/refs/tags/v2.0.0/telechargements/2.0.0/Desinstalleur-Linux-Ubuntu_2.0.0_all.deb">Télécharger le paquet Ubuntu (.deb)</a></strong>
  · <a href="https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/releases/tag/v2.0.0">Version 2.0.0</a>
  · <a href="GUIDE.md">Guide en français</a>
</p>

![Grille des applications avec leurs icônes, leur taille et les deux modes de désinstallation](apercus/Grille.png)

## Installer ou mettre à jour

1. [Téléchargez le fichier .deb](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/raw/refs/tags/v2.0.0/telechargements/2.0.0/Desinstalleur-Linux-Ubuntu_2.0.0_all.deb). Si la version 1.1.1 est ouverte, fermez-la.
2. Dans **Fichiers**, ouvrez le paquet avec le **Centre d’applications** ou l’installateur de logiciels. Cliquez sur **Installer** ou **Mettre à jour** et validez la demande du système.
3. Cherchez **Désinstalleur Linux Ubuntu** dans le menu des applications.

Le logiciel vise Ubuntu 22.04 et les versions ultérieures avec GNOME. Il utilise le thème GTK du bureau. Le paquet est fourni sans signature.

## Choisir ce qui sera retiré

Sélectionnez une application, choisissez **Simple** ou **En profondeur**, puis cliquez sur **Désinstaller…**. Vous pouvez encore annuler après avoir lu le récapitulatif.

| Format | Simple | En profondeur |
| --- | --- | --- |
| APT / DEB | Conserve les fichiers de configuration gérés par le paquet. | Purge ces fichiers et propose certains réglages et caches personnels. |
| Snap | Retire les données actives de tous les comptes. Snap crée normalement un instantané si cette fonction est activée. | Retire les mêmes données sans créer d’instantané. |
| Flatpak | Conserve le profil du compte. | Efface définitivement le profil et les autorisations après accord. |
| AppImage | Déplace le fichier dans la corbeille. | Propose aussi les dossiers portables et les raccourcis détectés. |
| Pipx | Retire l’environnement Python et ses commandes. | Propose aussi les réglages et le cache détectés. |

**Avant de confirmer**, vérifiez les chemins proposés et sauvegardez vos données utiles. Les éléments facultatifs à mettre à la corbeille sont décochés par défaut.

### Quand un logiciel en entraîne un autre

APT simule la désinstallation. Si plusieurs paquets doivent être retirés, une case supplémentaire vous demande de valider l’ensemble. Dans cet exemple, retirer Qt 5 Assistant entraînerait aussi le retrait de QGIS Desktop.

![Exemple de simulation APT avec six paquets et une confirmation supplémentaire](apercus/Confirmation.png)

## Retrouver une application

Passez en liste pour trier par nom, équipe, version, source, date ou taille. Les informations dépendent des métadonnées disponibles. La recherche ignore les accents et les majuscules.

![Vue détaillée des logiciels installés](apercus/Liste.png)

[Consulter le guide et les raccourcis](GUIDE.md) · [Signaler un problème](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/issues)

## Vérifications et développement

Les 18 tests unitaires et le parcours graphique avec des AppImage factices ont réussi sous Debian 13 avec GTK 3.24. Les retraits APT ont été simulés. Les essais de Snap, Flatpak et Pipx utilisent des données de test. L’installation sur Ubuntu et les désinstallations nécessitant les droits administrateur restent à valider en conditions réelles.

Pour reconstruire le paquet, utilisez Python 3.10 ou ultérieur, PyGObject, GTK 3.24 et `dpkg-deb`. Le parcours GTK requiert une session graphique et `dbus-run-session`. Depuis le dossier du projet, sans droits administrateur, lancez les commandes suivantes.

```bash
/usr/bin/python3 -B -m unittest discover -s tests
dbus-run-session -- /usr/bin/python3 -B tests/parcours_gtk.py
/usr/bin/python3 -B construire.py
```

Le fichier `Desinstalleur-Linux-Ubuntu_2.0.0_all.deb` est créé à la racine du projet.

[Licence MIT](LICENSE) · Florian Coassin
