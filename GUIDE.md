# Utiliser Soft Uninstaller

[Retour au projet](README.md) · [Télécharger la version 3.0.0](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/releases/tag/v3.0.0)

## Première ouverture

Téléchargez le [paquet Ubuntu (.deb)](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/raw/refs/tags/v3.0.0/telechargements/3.0.0/Soft-Uninstaller_3.0.0_all.deb). Si vous avez choisi l’archive complète, extrayez-la d’abord dans **Fichiers**. Un clic droit sur le paquet permet de choisir **Ouvrir avec** puis le **Centre d’applications** ou l’installateur de logiciels. Fermez l’ancienne application avant de mettre à jour la version 1.1.1 ou 2.0.0.

Une fois l’installation terminée, ouvrez **Soft Uninstaller** depuis le menu des applications de votre session habituelle. Le bureau demande les autorisations nécessaires au moment de l’opération.

## Choisir la langue

Au premier démarrage, cliquez sur **Utiliser la langue du système** ou sélectionnez une langue fixe, puis validez. Le bouton portant le code de la langue dans la barre d’outils ouvre à nouveau ce choix. La modification prend effet immédiatement.

En mode automatique, la langue est déterminée à chaque démarrage. Si la session ne propose aucune des langues prises en charge, le logiciel utilise l’anglais. Les dix traductions sont intégrées et fonctionnent hors ligne.

[Voir les dix interfaces](README.md#langues-et-aperçus)

## Trouver le bon logiciel

- Recherchez son nom, son identifiant ou son équipe. Par exemple, taper `gimp` retrouve « Éditeur d’image GIMP ».
- Si le même logiciel apparaît deux fois, regardez la **source**. Une application installée à la fois en Snap et en Flatpak possède deux installations distinctes.
- Cliquez sur une colonne pour trier la liste. Un second clic inverse l’ordre. Dans la grille, utilisez le bouton de tri.
- Le filtre **Tous les paquets APT** donne accès aux composants techniques non protégés, même sans lanceur. Un paquet peut fournir plusieurs applications.

Les icônes et couleurs varient avec le bureau. Une icône générique remplace les icônes introuvables. Un tiret marque les informations absentes. Les dates proviennent des journaux accessibles de dpkg. L’équipe de maintenance peut apparaître à la place de l’éditeur.

La somme des tailles connues donne une indication. L’espace libéré dépend aussi des fichiers partagés, des données conservées et du contenu de la corbeille.

## Vérifier la désinstallation

1. Fermez l’application à retirer et sauvegardez vos fichiers importants.
2. Sélectionnez le logiciel. Le mode **Simple** est rétabli à chaque nouvelle sélection.
3. Pour nettoyer aussi des réglages ou des données, choisissez **En profondeur**. [Comparez les effets selon le format](README.md#désinstaller-un-logiciel).
4. Cliquez sur **Désinstaller…**. Lisez les noms des paquets concernés et vérifiez chaque chemin avant de cocher une option. Annulez si un élément que vous souhaitez garder apparaît.
5. Confirmez. Attendez le message de fin et l’actualisation de la liste.

### Ce qui peut être conservé ou supprimé

- **APT / DEB** bloque notamment les retraits de composants protégés et les opérations qui supprimeraient plus de huit paquets. Il n’y a pas de nettoyage global des dépendances.
- **Snap** retire toutes les révisions et les données actives pour tous les comptes dans les deux modes. Le mode approfondi ne crée aucune sauvegarde. Les instantanés déjà présents sont conservés.
- **Flatpak** peut stocker des fichiers personnels dans le profil du compte. Leur suppression en profondeur est définitive. Si plusieurs installations détectées partagent l’identifiant, le mode approfondi est bloqué.
- **AppImage** permet de mettre à la corbeille le fichier, puis, sur demande, ses dossiers portables `.home` et `.config` et des raccourcis directs.
- **APT et Pipx** peuvent proposer des éléments dont le nom correspond à l’identifiant du logiciel ou du lanceur dans les dossiers de configuration et de cache. Vérifiez chaque chemin, car un nom peut être partagé.

Le mode approfondi ne garantit pas l’effacement de toutes les traces. Soft Uninstaller ne vide jamais la corbeille.

## Si une application manque

Actualisez la liste, effacez la recherche et revenez à **Toutes les sources**. Les formats facultatifs ne sont visibles que si leur gestionnaire est installé. Les paquets APT sans lanceur se trouvent sous **Tous les paquets APT**.

Les AppImage sont recherchées directement dans les dossiers personnels `Applications`, `Téléchargements`, `Downloads`, `.local/bin` et le dossier de téléchargement configuré. Les sous-dossiers et les liens symboliques sont ignorés.

## Raccourcis

| Action | Raccourci |
| --- | --- |
| Rechercher | Ctrl + F |
| Liste détaillée | Ctrl + 1 |
| Grandes icônes | Ctrl + 2 |
| Actualiser | F5 |
| Effacer la recherche | Échap |

Pour [signaler un problème](https://github.com/floriandaeder82-prog/Desinstalleur-Linux-Ubuntu/issues), indiquez la version d’Ubuntu, le format du logiciel et le message affiché. Masquez les noms de compte et chemins personnels dans les captures.
