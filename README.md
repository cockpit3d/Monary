# Monero-HDC Portable — CPU Linux x86-64

Moteur RandomX natif optimisé (préchargement mémoire, batch), basé sur RandomX 9d3e606. Les expériences HDC exactes n'ont pas montré de gain et ne sont donc pas activées. Le code est compilé avec -march=native ; AVX-512, AVX2, AES et cache sont détectés sur le processeur présent. Cela ne garantit pas un gain AVX-512 ni une VM RandomX entièrement vectorisée. Version testée sur Xeon AVX2 ; AVX-512 reste à valider sur matériel réel.

## Démarrage

Ubuntu/Debian x86-64, Python 3 (3.8+), gcc, g++, ar, réseau, environ 4 Gio de RAM disponibles au minimum. Si nécessaire : sudo apt install build-essential python3. Aucun sudo utilisé par le lanceur. N'utiliser que sur des machines où le minage est autorisé par le propriétaire et l'hébergeur.

    bash start.sh

Le lanceur compile pour le processeur local, vérifie le nœud distant, télécharge une version officielle épinglée de P2Pool (SHA-256 vérifié) et lance P2Pool Mini local puis le mineur. Il ne télécharge pas toute la blockchain. Il utilise par défaut node1-eu.monero.love (RPC 18089, ZMQ 18083). Aucun port public ouvert, aucun autostart système. Le terminal doit rester ouvert ; Ctrl+C arrête les deux processus.

Au premier démarrage depuis GitHub, saisir l'adresse publique principale Monero (ou définir MONERO_WALLET). Elle sera stockée uniquement dans config.local.json. Ne jamais saisir de clé privée. La validation de forme locale n'est pas une validation complète du checksum ; P2Pool valide l'adresse au démarrage.

    bash start.sh --threads 4
    bash start.sh --node NOM_DU_NOEUD --rpc-port 18089 --zmq-port 18083
    bash status.sh
    bash stop.sh

Threads : les CPU autorisés par l'affinité, le quota cgroup v2, la topologie physique/logique, le cache L3 et la RAM disponible sont pris en compte. Le mineur compare brièvement plusieurs nombres de threads, puis NTA/T0/T1 sur le nombre retenu. Ce n'est pas une recherche exhaustive ni une garantie d'optimum. L'option --threads persiste dans la configuration locale ; pour réactiver le choix automatique, remettre "threads": "auto". Le moteur supporte actuellement rx/0. En cas de mise à jour du protocole ou du nœud distant, vérifier les versions.

## Test hors ligne

    bash start.sh --self-test --tune

Ce test vérifie un vecteur officiel RandomX et huit hashes batch, puis teste les réglages sans P2Pool ni soumission de shares. Ne pas comparer les performances à une machine au repos si un autre mineur y tourne.

## GitHub

Créer un dépôt privé vide sur https://github.com/new, puis depuis le dossier décompressé de l'archive GitHub (sans adresse) :

    git init
    git add .
    git commit -m "Monero-HDC portable"
    git branch -M main
    git remote add origin https://github.com/VOTRE_COMPTE/Monero-HDC.git
    git push -u origin main

Sur une autre machine autorisée, git clone de votre dépôt privé (authentification GitHub requise), cd dans le dossier, puis bash start.sh. La première exécution demande votre adresse. L'archive personnelle inclut déjà config.local.json : ne la publier que dans un dépôt privé. Dans la version personnelle, config.local.json est inclus dans Git pour permettre le démarrage automatique : utiliser exclusivement un dépôt privé. Les binaires, journaux et caches restent ignorés.

## Structure / licences

src/ : moteur C++, client Stratum et autotune Python, scripts de compilation/lancement.
vendor/RandomX/ : source RandomX figée, licence BSD 3 clauses incluse.
config.example.json : configuration publique sans portefeuille.
P2Pool est téléchargé séparément, sous sa licence GPLv3. Le nœud distant est un service tiers ; disponibilité non garantie. Une part Stratum acceptée n'est pas une récompense P2Pool.


## Mode mineur distant (Tailscale)

Sur un serveur P2Pool déjà actif en localhost:3333, installer Tailscale et authentifier les deux machines dans le même réseau privé autorisé. Sur le serveur :

    sudo tailscale serve --bg --tcp=3333 tcp://127.0.0.1:3333
    tailscale ip -4

Restreindre le port 3333 aux appareils de minage autorisés via les règles d'accès du réseau Tailscale. Ne pas utiliser Funnel (public). Sur le VPS client, après installation des dépendances et Tailscale :

    bash start.sh --remote-stratum IP_TAILSCALE:3333

Le portefeuille utilisé est celui du P2Pool serveur. Aucun P2Pool local, RPC ou ZMQ nécessaire. Le journal reste dans run/miner.log. Ctrl+C arrête uniquement le mineur distant. Le réseau privé et le minage doivent être autorisés par l'hébergeur. Ce mode n'est pas destiné à contourner une interdiction de minage.


## Proxy HTTP CONNECT standard

Uniquement pour un proxy et un service Stratum dont l'utilisation est autorisee. Le proxy doit prendre en charge CONNECT et le trafic Stratum TCP. Un code CONNECT 200 seul ne suffit pas. Le mode refuse de demarrer sans job Stratum valide. Aucun encapsulage HTTP ou changement de protocole pour contourner un filtre.

    python3 src/launch.py --remote-stratum IP_P2POOL:PORT --via-http-proxy --check-stratum
    bash start.sh --remote-stratum IP_P2POOL:PORT --via-http-proxy

Le proxy est lu depuis http_proxy ou HTTP_PROXY. Le serveur doit deja fournir Stratum sur l'adresse indiquee. Le port HTTP de diagnostic 9491 de Neuron n'est pas un serveur Stratum. P2Pool local reste prive. Le test ne soumet aucune part.


### Relais TLS authentifie (facultatif)

Un relais sur un serveur dont vous etes administrateur peut exposer P2Pool local sur un port TLS. Utiliser uniquement si l'hebergeur autorise le minage et le transport CONNECT/Stratum. Le relais utilise un certificat TLS epingle et un token aleatoire prive. Il n'effectue aucun encapsulage HTTP ni changement automatique de port ou de transport si le proxy refuse.

    python3 src/relay.py --bind IP_DU_SERVEUR --port 9491 --cert CERT.pem --key CLE.pem --token-file TOKEN.txt

Client via un proxy HTTP CONNECT autorise :

    bash start.sh --remote-stratum IP_DU_SERVEUR:9491 --via-http-proxy --relay-tls-pin EMPREINTE_SHA256

Le token est demande au terminal sans echo (ou MONARY_RELAY_TOKEN). Ne jamais publier le token ni la cle privee TLS. Ajouter --check-stratum au lanceur Python pour ne demander qu'un job, sans minage.


### Connexion privee SSH autorisee (sans proxy)

Sur une machine autorisee qui peut joindre le serveur SSH de Neuron directement, ouvrir un terminal et garder le tunnel actif :

    ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:3334:127.0.0.1:3333 abd@185.246.84.210

Verifier la cle hote SSH. Dans un deuxieme terminal, depuis Monary :

    python3 src/launch.py --remote-stratum 127.0.0.1:3334 --check-stratum
    bash start.sh --remote-stratum 127.0.0.1:3334

Aucun port P2Pool public, aucun relais TLS public ni token requis. Le tunnel utilise SSH standard et ne fonctionne que si l'acces SSH et le minage sont autorises. En cas de filtrage cote hebergeur, demander son autorisation; ne pas contourner ses restrictions.

## Prototype navigateur

Voir [web/README.md](web/README.md) pour le benchmark RandomX WebAssembly et le mode WSS expérimental. Aucun minage automatique depuis le navigateur.
