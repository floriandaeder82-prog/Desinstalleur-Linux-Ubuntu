<p align="center">
  <img src="paquet/usr/share/icons/hicolor/scalable/apps/soft-uninstaller.svg" width="80" height="80" alt="">
</p>
<h1 align="center">Soft Uninstaller</h1>
<p align="center">Désinstallez vos logiciels sans ouvrir le terminal, dans l’une des dix langues disponibles.</p>
<p align="center">
  <strong><a href="https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/raw/refs/tags/v3.0.0/telechargements/3.0.0/Soft-Uninstaller_3.0.0_all.deb">Télécharger pour Ubuntu (.deb)</a></strong>
  · <a href="https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/releases/tag/v3.0.0">Version 3.0.0</a>
  · <a href="GUIDE.md">Guide</a>
  · <a href="https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/raw/refs/tags/v3.0.0/telechargements/3.0.0/Soft-Uninstaller_3.0.0.zip">Archive complète (.zip)</a>
</p>

<p align="center">
  <img src="apercus/premier-lancement.png" alt="Premier démarrage et choix de la langue" width="504">
</p>

## Installation sur Ubuntu

1. Si vous utilisiez le Désinstalleur Linux Ubuntu, fermez-le. Inutile de le désinstaller.
2. Ouvrez [**Soft-Uninstaller_3.0.0_all.deb**](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/raw/refs/tags/v3.0.0/telechargements/3.0.0/Soft-Uninstaller_3.0.0_all.deb) dans le Centre d’applications ou l’installateur de logiciels. Choisissez **Installer** ou **Mettre à jour**.
3. Dans le menu des applications, cherchez **Soft Uninstaller**. Lancez-le avec votre compte habituel.
4. Au premier démarrage, gardez **Utiliser la langue du système** ou choisissez une langue. Cliquez sur **Continuer**.

Le bouton portant le code de langue, par exemple **FR**, permet de changer de langue sans relancer le logiciel. Le réglage est mémorisé pour votre compte. En mode automatique, Soft Uninstaller suit les préférences linguistiques de la session à chaque lancement et utilise l’anglais si aucune des langues préférées n’est disponible.

Le paquet vise Ubuntu 22.04 ou ultérieur avec GNOME. Il conserve l’identifiant Debian `desinstalleur-linux-ubuntu` pour les mises à jour depuis les versions 1.1.1 et 2.0.0. Le paquet est fourni sans signature.

## Langues et aperçus

Les traductions sont incluses dans l’application et fonctionnent hors ligne. Le nom des logiciels installés dépend des traductions fournies par leurs lanceurs. Les messages techniques des gestionnaires de paquets et les fenêtres d’authentification du bureau peuvent avoir leur propre langue.

| Langue | Aperçu de l’interface |
| --- | --- |
| Anglais | [English](apercus/en.png) |
| Mandarin écrit en chinois simplifié | [简体中文](apercus/zh.png) |
| Hindi | [हिन्दी](apercus/hi.png) |
| Espagnol | [Español](apercus/es.png) |
| Arabe standard, de droite à gauche | [العربية](apercus/ar.png) |
| Français | [Français](apercus/fr.png) |
| Bengali | [বাংলা](apercus/bn.png) |
| Portugais du Brésil | [Português (Brasil)](apercus/pt.png) |
| Russe | [Русский](apercus/ru.png) |
| Indonésien | [Bahasa Indonesia](apercus/id.png) |

Si certains caractères s’affichent sous forme de carrés, vérifiez la présence des polices recommandées `fonts-noto-core` et `fonts-noto-cjk` sur le système.

## Désinstaller un logiciel

![Applications en grandes icônes](apercus/grille.png)

Sélectionnez une application, vérifiez la source et choisissez un mode. Cliquez sur **Désinstaller…** pour consulter le récapitulatif. Vous pouvez encore annuler. Enregistrez vos documents et sauvegardez les données importantes avant de confirmer.

| Format | Simple | En profondeur |
| --- | --- | --- |
| APT / DEB | Conserve les fichiers de configuration du paquet. | Purge la configuration des paquets indiqués et propose certains réglages et caches personnels. |
| Snap | Retire toutes les révisions et les données actives de tous les comptes. Une sauvegarde temporaire est normalement créée si les instantanés sont activés. | Retire ces éléments sans créer d’instantané. |
| Flatpak | Conserve le profil de l’application. | Efface définitivement le profil de votre compte, ses fichiers et ses autorisations, après accord. |
| AppImage | Déplace le fichier dans la corbeille. | Propose aussi les dossiers portables et les raccourcis directs détectés. |
| Pipx | Retire l’environnement Python et ses commandes. | Propose aussi les réglages et le cache détectés. |

Les éléments personnels facultatifs à déplacer dans la corbeille restent décochés par défaut. Vérifiez chaque chemin, certains dossiers pouvant être partagés. Le mode en profondeur ne garantit pas l’effacement de toutes les traces.

APT simule le retrait. Une confirmation supplémentaire est nécessaire si plusieurs paquets doivent partir. Le logiciel bloque notamment les opérations qui touchent un composant protégé ou qui retirent plus de huit paquets. Aucun nettoyage global des dépendances n’est exécuté.

**Raccourcis** — Ctrl + F pour chercher, Ctrl + 1 pour la liste, Ctrl + 2 pour les grandes icônes et F5 pour actualiser.

## Vérifications et développement

Les 25 tests unitaires, les parcours GTK et les vérifications d’affichage dans les dix langues ont été effectués sous Debian 13 avec GTK 3.24. Le parcours de désinstallation emploie des fichiers AppImage factices dans un dossier temporaire. L’installation sur Ubuntu et les retraits avec droits administrateur restent à valider en conditions réelles.

Les catalogues se trouvent dans `paquet/usr/lib/soft-uninstaller/locales`. La préférence est enregistrée dans `$XDG_CONFIG_HOME/soft-uninstaller/language`, généralement `~/.config/soft-uninstaller/language`. Seule la valeur `system` ou le code de la langue y est enregistré.

Pour les développeurs, depuis ce dossier avec Python système 3.10 ou ultérieur, PyGObject, GTK 3.24 et dpkg-deb, les commandes suivantes lancent les tests et reconstruisent le paquet. Les deux parcours GTK demandent un bureau graphique, une session non privilégiée et dbus-run-session.

```bash
/usr/bin/python3 -B -m unittest discover -s tests
dbus-run-session -- /usr/bin/python3 -B tests/langues_gtk.py
dbus-run-session -- /usr/bin/python3 -B tests/parcours_gtk.py
/usr/bin/python3 -B construire.py
```

[Sommes de contrôle](telechargements/3.0.0/SHA256SUMS) · [Versions précédentes](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/releases) · [Licence MIT](LICENSE) · Florian Coassin
