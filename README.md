# SymRet

기호적 그래프에서 belief 철회와 재추론을 평가하는 버전별 데이터셋.
공통 [Rule Statement](docs/rules/index.html)를 생성기와 독립 검증기에 구현했다.
Python 3.11+ 표준 라이브러리만 사용하며 GPU나 teacher API는 필요 없다.

| 버전 | 그래프 설정 | support | 현재 검증 후보 |
| --- | --- | --- | --- |
| v1 | 고정 크기: width 5 × depth 6 (30 nodes) | 1–2 per node | 50 graphs · 3,252 queries |

v1은 train 30 / validation 10 / test 10이며 그래프는 split 간 분리된다. 각 추론 노드의 초기 유효 support를 독립적으로 1개 또는 2개로 추출한다. v2는 저장소에서 제외했다. 기존 소스는 Git에서 제외되는 로컬 `runs/archive/`에 보관한다.

## 규칙과 실행

- A-1/A-2: dependency 순서와 rule 번호순 activation, 최신 유효 이력 우선.
- A-3/R-1: support 철회 뒤 기존 최신 support 복원. 같은 값 복원도 허용; 없으면 U.
- C-1: 기존 target 이력을 보존하고 rule justification 없는 CF 기록을 맨 위에 추가.
- R-2/R-3: forward support 유지·철회 후 backward cut 적용. 새 규칙 activation 없음.
- C-2: 보호된 CF 값에서 최종 전파 시작. 이후 값이 바뀐 노드에서만 전파 지속.

실행: **inference → target_assignment → forward_retraction → backward_retraction → recomputation**.
CF 기록은 한 번만 추가한다. 최종 단계에서는 기존 CF 할당으로 계산을 시작한다.
v1은 **RHP (Retraction + History-based Propagation) 없음**을 명시한다. 철회 중 recency로 복원된 값이 새 규칙을 활성화하지 않는다. 기존 support의 철회·복원 및 validity maintenance는 수행하며 최종 CF 전파는 유지한다.

각 버전의 `metadata/rule_contract.json`이 기계 판독 명세다.
현재 v1 semantics는 `symret_v1_support1to2_no_rhp_v1`이다.
이전 deferred-CF 및 v2 graph-wide recompute 후보는 새 의미론과 호환되지 않는다.
기존 runs는 보존했고, 새 evaluator는 이전 semantics를 거절한다.

## 생성과 검증

```bash
bash shells/make_dataset.sh --version v1 --profile evaluation --run trial-001
python evaluation/evaluate.py --data runs/v1/trial-001/data --output runs/v1/trial-001/audit.json
python -m unittest discover -s versions/v1/generation/tests -v

```

`--dry-run`은 계획만 출력한다. 기존 run 경로는 덮어쓰지 않는다.
현재 v1 웹 후보는 `runs/v1/support1to2-no-rhp-20261020-001`이다.
Source hash, contract, checksums, production replay와 독립 reference의
값·이력·cut·workload, query label과 selection을 검증했다.
쿼리 ID에 semantics와 query schema를 포함하므로 이전 정답과 구분된다.

4 task는 각 단계 직전/직후의 T/F/U 값 변화를 BM/BU로 표시한다.
CF setup은 별도 checkpoint이며 네 task workload에는 포함하지 않는다.
Inference는 모든 노드를 포함한다. Revision은 frozen initial governing route로
on/off-path를 나눠 BM/BU별 최대 2개를 뽑고 부족한 조합은 그대로 보고한다.
상세한 endpoint와 파일 형식은 버전별 SCHEMA.md에 있다.

## 웹 페이지

```bash
bash shells/serve.sh
python shells/export_graph_gallery.py --data runs/v1/support1to2-no-rhp-20261020-001/data
```

http://127.0.0.1:8000/ · `/rules/` · `/v1/`.
GitHub Pages는 문서를 포함한 브랜치의 `/docs`에서 제공한다.
웹 갤러리는 검증된 후보를 내보낸 것으로 release가 아니다.
데이터와 실행 결과는 Git에서 제외하고 생성 코드·메타데이터·웹 예시는 추적한다.
Freeze·upload·원격 게시를 실행하지 않았다. 로컬 release 절차는
[versioning guide](docs/versioning.md)를 참고한다.

### Website graph preview

The gallery exporter includes five graphs per split by default (15 previews total).
Only `docs/assets/v1-graphs/index.json` and `preview-*.json` are included in Git;
full graph payloads remain local and are ignored. Dataset statistics still describe
all 50 graphs. The browser loads the selected preview on demand and retains at
most three graph payloads in memory.

To inspect the complete gallery locally without replacing the website preview:

```bash
python shells/export_graph_gallery.py --data runs/v1/support1to2-no-rhp-20261020-001/data --all-graphs --output runs/v1/gallery-full
```
