# PoC 3 — Implantação

Duas opções, do [ADR-006](../../adr/ADR-006-nuvem.md): contêiner com duas réplicas em Kubernetes (A) e
função acionada por evento, com os serviços da AWS simulados pelo Moto (B).
A saída de uma execução está em [evidencia.md](evidencia.md).

## Requisitos

- Docker.
- Para a opção A: [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installation) (testado com a v0.33.0) e `kubectl`.
- Terminal Git Bash, Linux ou macOS.

Todos os comandos são executados nesta pasta.

## Opção A — contêiner em Kubernetes

Criar o cluster local e carregar as duas versões da imagem. O arquivo `kubeconfig.yaml` evita alterar a configuração do seu `kubectl`.

```bash
kind create cluster --name loja-aurora --kubeconfig kubeconfig.yaml --wait 120s
docker build --build-arg VERSAO=1.0 -t loja-poc3-api:1.0 a-conteiner
docker build --build-arg VERSAO=2.0 -t loja-poc3-api:2.0 a-conteiner
kind load docker-image loja-poc3-api:1.0 loja-poc3-api:2.0 --name loja-aurora
```

Implantar e apagar um Pod (troque `NOME-DO-POD` por um nome listado):

```bash
kubectl --kubeconfig kubeconfig.yaml apply -f a-conteiner/k8s.yaml
kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
kubectl --kubeconfig kubeconfig.yaml delete pod NOME-DO-POD
kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
```

Publicar a versão 2.0 e voltar:

```bash
kubectl --kubeconfig kubeconfig.yaml set image deployment/api api=loja-poc3-api:2.0
kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
kubectl --kubeconfig kubeconfig.yaml exec deploy/api -- python -c "import urllib.request as u; print(u.urlopen('http://api/versao').read().decode())"
kubectl --kubeconfig kubeconfig.yaml rollout undo deployment/api
kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=120s
kubectl --kubeconfig kubeconfig.yaml exec deploy/api -- python -c "import urllib.request as u; print(u.urlopen('http://api/versao').read().decode())"
```

Tentar uma imagem que não existe. O `rollout status` deve falhar, e a versão anterior continua atendendo:

```bash
kubectl --kubeconfig kubeconfig.yaml set image deployment/api api=loja-poc3-api:9.9
kubectl --kubeconfig kubeconfig.yaml rollout status deployment/api --timeout=30s
kubectl --kubeconfig kubeconfig.yaml get pods -l app=api
kubectl --kubeconfig kubeconfig.yaml rollout undo deployment/api
```

Encerrar:

```bash
kind delete cluster --name loja-aurora --kubeconfig kubeconfig.yaml
```

## Opção B — função acionada por evento

```bash
docker build -t loja-poc3-funcao b-funcao
docker run --rm loja-poc3-funcao
```

```mermaid
flowchart LR
    s3["S3<br/>catalogo-imagens"] -->|evento| fila["SQS<br/>miniaturas"] --> funcao["funcao.handler"] --> destino["S3<br/>catalogo-miniaturas"]
    fila -. após 3 recebimentos .-> dlq["SQS<br/>miniaturas-dlq"]
```

O Moto simula S3, SQS, a notificação entre eles e o envio à DLQ. **Ele não executa a função:** `simular.py` faz o papel do mapeamento entre a fila e a função, chamando `handler` com o evento no formato da AWS.

## O que esta PoC não demonstra

- Queda de nó ou de zona: o cluster local tem um único nó.
- Escala automática, carga e custo.
- Execução em Lambda: limites de tempo e memória, partida a frio e permissões.
- Banco, cache, broker e gateway no cluster: a API da opção A é mínima.

## Origem do código

Escrito para este projeto, sem reaproveitar o código das ODAs.
