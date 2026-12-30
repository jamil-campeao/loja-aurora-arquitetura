# Evidência — PoC 3

Execução de 2026-12-30, com os comandos do [README.md](README.md), em um cluster recém-criado.

## Opção A — Pod recriado

Um Pod é apagado e o Kubernetes cria outro, mantendo duas réplicas.

```console
$ kubectl --kubeconfig kubeconfig.yaml apply -f a-conteiner/k8s.yaml
deployment.apps/api created
service/api created

$ kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
Waiting for deployment "api" rollout to finish: 0 of 2 updated replicas are available...
Waiting for deployment "api" rollout to finish: 1 of 2 updated replicas are available...
deployment "api" successfully rolled out

$ kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
NAME                  READY   STATUS    RESTARTS   AGE
api-d86485d4d-7zb2f   1/1     Running   0          5s
api-d86485d4d-vjcnm   1/1     Running   0          5s

$ kubectl --kubeconfig kubeconfig.yaml delete pod api-d86485d4d-7zb2f
pod "api-d86485d4d-7zb2f" deleted from default namespace

$ kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
deployment "api" successfully rolled out

$ kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
NAME                  READY   STATUS    RESTARTS   AGE
api-d86485d4d-qclk4   1/1     Running   0          10s
api-d86485d4d-vjcnm   1/1     Running   0          15s

```

## Opção A — nova versão e `rollout undo`

```console
$ kubectl --kubeconfig kubeconfig.yaml exec deploy/api -- python -c "import urllib.request as u; print(u.urlopen('http://api/versao').read().decode())"
{"versao": "1.0", "pod": "api-d86485d4d-vjcnm"}

$ kubectl --kubeconfig kubeconfig.yaml set image deployment/api api=loja-poc3-api:2.0
deployment.apps/api image updated

$ kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "api" rollout to finish: 1 old replicas are pending termination...
deployment "api" successfully rolled out

$ kubectl --kubeconfig kubeconfig.yaml exec deploy/api -- python -c "import urllib.request as u; print(u.urlopen('http://api/versao').read().decode())"
{"versao": "2.0", "pod": "api-5f9fbbb9f7-5bwr5"}

$ kubectl --kubeconfig kubeconfig.yaml rollout undo deployment/api
Warning: resource deployments/api was previously managed with 'kubectl apply'. Rolling back will not update the kubectl.kubernetes.io/last-applied-configuration annotation, which may cause unexpected behavior on future 'kubectl apply' operations. Consider using 'kubectl apply' with your previous configuration file instead.
deployment.apps/api rolled back

$ kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "api" rollout to finish: 1 old replicas are pending termination...
deployment "api" successfully rolled out

$ kubectl --kubeconfig kubeconfig.yaml exec deploy/api -- python -c "import urllib.request as u; print(u.urlopen('http://api/versao').read().decode())"
{"versao": "1.0", "pod": "api-d86485d4d-d9zt8"}

```

## Opção A — imagem inexistente

A atualização trava sem derrubar a versão anterior, e o `rollout undo` a remove.

```console
$ kubectl --kubeconfig kubeconfig.yaml set image deployment/api api=loja-poc3-api:9.9
deployment.apps/api image updated

$ kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=30s
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "api" rollout to finish: 1 out of 2 new replicas have been updated...
error: timed out waiting for the condition

$ kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
NAME                   READY   STATUS         RESTARTS   AGE
api-664ff7bfbc-wpqw2   0/1     ErrImagePull   0          30s
api-d86485d4d-d9zt8    1/1     Running        0          35s
api-d86485d4d-zrm6h    1/1     Running        0          37s

$ kubectl --kubeconfig kubeconfig.yaml exec deploy/api -- python -c "import urllib.request as u; print(u.urlopen('http://api/versao').read().decode())"
{"versao": "1.0", "pod": "api-d86485d4d-zrm6h"}

$ kubectl --kubeconfig kubeconfig.yaml rollout undo deployment/api
Warning: resource deployments/api was previously managed with 'kubectl apply'. Rolling back will not update the kubectl.kubernetes.io/last-applied-configuration annotation, which may cause unexpected behavior on future 'kubectl apply' operations. Consider using 'kubectl apply' with your previous configuration file instead.
deployment.apps/api rolled back

$ kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
deployment "api" successfully rolled out

$ kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
NAME                   READY   STATUS        RESTARTS   AGE
api-664ff7bfbc-wpqw2   0/1     Terminating   0          32s
api-d86485d4d-d9zt8    1/1     Running       0          37s
api-d86485d4d-zrm6h    1/1     Running       0          39s

$ kubectl --kubeconfig kubeconfig.yaml describe deployment api | grep -E 'Image:|Liveness|Readiness|StrategyType|RollingUpdateStrategy|^Replicas'
Replicas:               2 desired | 2 updated | 2 total | 2 available | 0 unavailable
StrategyType:           RollingUpdate
RollingUpdateStrategy:  0 max unavailable, 1 max surge
    Image:      loja-poc3-api:1.0
    Liveness:      http-get http://:8000/vivo delay=5s timeout=1s period=5s #success=1 #failure=3
    Readiness:     http-get http://:8000/pronto delay=0s timeout=1s period=2s #success=1 #failure=3

```

## Opção B — miniatura e DLQ

```console
$ docker run --rm loja-poc3-funcao
== 1. Imagem nova gera miniatura ==
     tentativa 1: miniatura gerada para ['panelas/panela 24cm.jpg']
     original 1200x800, miniatura 200x133
[OK] miniatura gerada

== 2. Arquivo corrompido vai para a DLQ ==
     tentativa 1: falha em ['panelas/corrompida.jpg'] (UnidentifiedImageError)
     tentativa 2: falha em ['panelas/corrompida.jpg'] (UnidentifiedImageError)
     tentativa 3: falha em ['panelas/corrompida.jpg'] (UnidentifiedImageError)
     mensagens na DLQ: 1 -> ['panelas/corrompida.jpg']
[OK] mensagem na DLQ e nenhuma miniatura para o arquivo corrompido

RESULTADO: todas as verificações passaram
```
