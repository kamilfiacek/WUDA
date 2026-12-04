# WUDA na Kubernetes (K3s + Helm)

## 1. Klaster: Ubuntu w WSL2 + K3s

K3s ma w zestawie Traefika (Ingress Controller) i `local-path` (storage dla PVC), więc nic więcej nie trzeba doinstalowywać.

### 1.1 Przygotowanie WSL2 (jednorazowo)

K3s w WSL2 wymaga dwóch rzeczy: włączonego systemd i cgroup v2 (nowy kubelet nie startuje na cgroup v1).

**cgroup v2** - w Windowsie utwórz plik `C:\Users\<użytkownik>\.wslconfig` (jeśli ma już sekcję `[wsl2]`, dopisz tylko linię `kernelCommandLine`):

```ini
[wsl2]
kernelCommandLine = cgroup_no_v1=all
```

> [!IMPORTANT]
> Zmiany działają dopiero po restarcie WSL: w PowerShellu `wsl --shutdown` i ponowne otwarcie Ubuntu.

### 1.2 Instalacja K3s i Helma

```bash
# K3s
curl -sfL https://get.k3s.io | sh -

# kubeconfig dla zwykłego użytkownika
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown $USER ~/.kube/config
echo 'export KUBECONFIG=$HOME/.kube/config' >> ~/.bashrc
export KUBECONFIG=$HOME/.kube/config

# Helm
curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-4
chmod 700 get_helm.sh
./get_helm.sh
```

> [!NOTE]
> Zmienna `KUBECONFIG` jest potrzebna, bo `kubectl` z K3s domyślnie czyta `/etc/rancher/k3s/k3s.yaml`, który jest dostępny tylko dla roota (błąd `permission denied`). Helm używa `~/.kube/config` bez dodatkowych ustawień.

Sprawdzenie:

```bash
kubectl get nodes                 # węzeł w stanie Ready
kubectl get pods -n kube-system   # traefik Running
```

> [!TIP]
> Po restarcie WSL (`wsl --shutdown`) K3s startuje sam dzięki systemd, ale pierwsze uruchomienie może potrwać minutę. Gdy klaster nie odpowiada, sprawdź `sudo systemctl status k3s`.

## 2. Instalacja aplikacji

Z katalogu głównego repozytorium:

### 2.1 Przygotowanie sekretów na własnym klastrze

W repozytorium znajduje się plik `sealed-secret.yaml`, ale jest on zaszyfrowany kluczem klastra jednego z właścicieli repozytorium. Na innym klastrze nie zostanie odszyfrowany. Przed instalacją aplikacji trzeba wygenerować własny plik SealedSecret.

Jeśli kontroler Sealed Secrets nie jest jeszcze zainstalowany, wykonaj:

```bash
helm repo add sealed-secrets https://bitnami-labs.github.io/sealed-secrets
helm repo update
helm install sealed-secrets-controller sealed-secrets/sealed-secrets \
  --namespace kube-system \
  --create-namespace
```

Potrzebne jest również lokalnie zainstalowane narzędzie `kubeseal`.

Pobierz certyfikat publiczny kontrolera ze swojego klastra:

```bash
kubeseal --fetch-cert \
  --controller-name sealed-secrets-controller \
  --controller-namespace kube-system \
  > sealed-secrets-cert.pem
```

Utwórz Kubernetes Secret z własnym kluczem Django i hasłem do bazy:

```bash
kubectl create secret generic wuda-secret \
  --namespace default \
  --from-literal=SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=DB_PASSWORD='wymysl-mocne-haslo'
```

Zaszyfruj Secret za pomocą certyfikatu swojego klastra:

```bash
kubectl get secret wuda-secret -n default -o json \
  | kubeseal --format yaml \
      --cert sealed-secrets-cert.pem \
      --scope strict \
      > helm/wuda/templates/sealed-secret.yaml
```

> [!IMPORTANT]
> Wygenerowany plik `helm/wuda/templates/sealed-secret.yaml` jest przeznaczony dla twojego klastra. Zastępuje lokalnie plik znajdujący się w repozytorium, ale nie należy commitować tej zmiany ani udostępniać wygenerowanego pliku. Każdy klaster musi mieć własny SealedSecret.

### 2.2 Instalacja aplikacji

Po przygotowaniu własnego SealedSecret zainstaluj aplikację:

```bash
helm install wuda ./helm/wuda --wait

kubectl get pods
```

Powinny działać: `wuda-postgres-0` i dwa pody `wuda-web-...` (minimum HPA). Job `wuda-migrate` wykonuje migracje po instalacji i sam się usuwa po sukcesie.

Dostęp z przeglądarki w Windowsie: dodaj do pliku `C:\Windows\System32\drivers\etc\hosts` (edytuj jako administrator) wpis

```text
127.0.0.1 wuda.local
```

a potem otwórz http://wuda.local/polls/.

> [!NOTE]
> WSL2 przekierowuje porty z Ubuntu na `localhost` Windowsa, więc Traefik jest dostępny pod `127.0.0.1`. Jeśli to nie działa, wpisz zamiast tego adres z `hostname -I` w Ubuntu (zmienia się po restarcie WSL).

Szybki test w samym Ubuntu (działa zawsze):

```bash
curl -H "Host: wuda.local" http://localhost/polls/
```

Konto administratora (jednorazowo):

```bash
kubectl exec -it deploy/wuda-web -- python manage.py createsuperuser
```

Usunięcie aplikacji:

```bash
helm uninstall wuda
```

> [!NOTE]
> PVC z danymi bazy zostaje po odinstalowaniu.

## 3. Konfiguracja

Wszystkie ustawienia są w `helm/wuda/values.yaml`.

**Zmienne środowiskowe aplikacji** - sekcja `env` (trafia do ConfigMap, każdy wpis to zmienna w kontenerze):

```bash
helm upgrade wuda ./helm/wuda --reset-then-reuse-values \
  --set env.DEBUG=True \
  --set env.ALLOWED_HOSTS="inna.domena\,192.168.1.10"
```

`ALLOWED_HOSTS` jest składane automatycznie z `localhost` i `ingress.host`, a `env.ALLOWED_HOSTS` służy tylko do dopisania dodatkowych hostów. Zmiana domeny to samo `--set ingress.host=moja.domena`.

Po zmianie konfiguracji aplikacji pody restartują się automatycznie. Sekrety (`SECRET_KEY`, `DB_PASSWORD`) są przechowywane w Kubernetes Secret, który kontroler Sealed Secrets tworzy na podstawie zasobu SealedSecret. Po zmianie wartości sekretu należy ponownie uruchomić pody, aby kontenery pobrały nowe wartości.

**Wersja aplikacji:** tag obrazu to `appVersion` z `Chart.yaml` (format `sha-<commit>`) i jest to jedyne miejsce, w którym się go zmienia. CI publikuje taki tag dla każdego commita na `master`: 7 pierwszych znaków hasha (`git log origin/master -1 --format=%h`), listę widać też w zakładce Packages repozytorium na GitHubie. Aktualizacja: zmień `appVersion` w `Chart.yaml` (i zrób commit), a potem:

```bash
helm upgrade wuda ./helm/wuda --reset-then-reuse-values
```

> [!IMPORTANT]
> **Migracje muszą być zgodne wstecz.** Przy `helm upgrade` migracje wykonują się przed podmianą podów, więc stare pody przez cały rollout działają już na nowym schemacie. Zmiany niezgodne wstecz rozkłada się na dwa wydania: najpierw dodajesz nowe kolumny (nullable albo z `db_default`, a nie z samym `default`, który Django usuwa z bazy po migracji), a stare usuwasz dopiero w kolejnym wydaniu.

**Skalowanie i dostępność:** domyślnie HPA utrzymuje 2–5 podów web (cel 70% CPU względem `requests.cpu`), a PodDisruptionBudget pozwala wyłączyć naraz najwyżej jeden pod (np. przy `kubectl drain`). Podgląd: `kubectl get hpa,pdb`. Bez autoskalowania: `--set autoscaling.enabled=false --set replicaCount=N` (PDB powstaje tylko przy N > 1).

**Baza:** StatefulSet z Postgresem (wersja w `postgres.image`) i PVC.

> [!WARNING]
> Hasło bazy jest ustawiane przy pierwszym starcie Postgresa i zapisane w PVC. Późniejsza zmiana `DB_PASSWORD` w Helmie go nie zmieni - trzeba usunąć PVC (`kubectl delete pvc data-wuda-postgres-0`) albo zmienić hasło w samej bazie.

## Do zrobienia

- **Sekrety:** zamiast domyślnych wartości w `values.yaml` użyć Sealed Secrets.
- **Sondy:** readiness i liveness używają `tcpSocket`, więc sprawdzają tylko, czy gunicorn nasłuchuje, a nie czy Django odpowiada. Przykładowo: w Django widok `/healthz/` zwracający 200 bez zapytań do bazy, a w chartcie `httpGet` na `/healthz/` z nagłówkiem `Host: localhost` (`localhost` jest zawsze w `ALLOWED_HOSTS`).
- **Postgres to pojedynczy punkt awarii:** repliki web chronią przed awarią poda, ale nie bazy.
- **Chart poza CI:** workflow GitHub Actions nie sprawdza chartu. Warto dodać do joba `quality` kroki `helm lint ./helm/wuda` i `helm template wuda ./helm/wuda`, żeby błędy w szablonach wychodziły w PR, a nie dopiero przy `helm upgrade`.
- **Etykiety:** zasoby mają tylko etykietę `app: <release>-web` lub `app: <release>-postgres`. Standardem są etykiety `app.kubernetes.io/*` (name, instance, version, managed-by) w `_helpers.tpl`. Zmiana selektorów wymaga reinstalacji (`helm uninstall` + `helm install`, PVC zostaje).
