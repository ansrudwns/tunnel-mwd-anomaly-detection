# Tunnel MWD Anomaly Detection

Tunnel MWD 데이터와 RMR 변화를 활용해 지반 위험 구간을 추정한 학부 연구 경험 정리용 저장소입니다.

이 프로젝트는 원본 연구 데이터를 공개하지 않고, 포트폴리오 검토자가 문제 정의, 실험 설계, 모델 비교 방식, 결과 해석 흐름을 이해할 수 있도록 공개 가능한 코드와 요약 문서만 정리합니다.

## Project Overview

터널 천공 장비에서 수집되는 MWD(Measurement While Drilling) 신호는 굴진 중 지반 상태 변화를 간접적으로 반영합니다. 이 프로젝트에서는 천공 속도, 회전 압력, 피드 압력 등의 시계열 데이터를 이용해 이상 구간을 탐지하고, RMR 값의 저하 구간을 위험 구간의 proxy label로 삼아 모델 성능을 비교했습니다.

## Architecture

```mermaid
flowchart LR
  A["MWD drilling signals"] --> B["Preprocessing"]
  R["RMR records"] --> C["RMR decrease intervals"]
  B --> D["Feature selection"]
  D --> E["Standard scaling"]
  E --> F{"Anomaly model"}
  F --> G["Isolation Forest"]
  F --> H["LOF"]
  F --> I["One-Class SVM"]
  G --> J["Risk interval extraction"]
  H --> J
  I --> J
  J --> K["Merge and filter intervals"]
  C --> L["Depth-bin evaluation"]
  K --> L
  L --> M["Precision / Recall / F1 / OMC"]
```

## What This Repository Shows

- 현장 MWD 데이터를 분석 가능한 형태로 전처리하는 흐름
- Isolation Forest, Local Outlier Factor, One-Class SVM 기반 비지도 이상 탐지 비교
- 위험 구간을 깊이 구간 단위로 병합하고 필터링하는 후처리
- RMR 저하 구간과 예측 위험 구간을 depth bin 단위로 비교하는 평가 방식
- feature 조합, contamination, 병합 거리, 최소 구간 길이 등 하이퍼파라미터 실험

## Repository Structure

```text
.
├─ docs/
│  └─ results-summary.md
├─ src/
│  ├─ isolation_forest/
│  │  ├─ experiment_gui.py
│  │  └─ plot_results.py
│  ├─ lof/
│  │  ├─ experiment_gui.py
│  │  └─ plot_results.py
│  └─ one_class_svm/
│     ├─ experiment_gui.py
│     └─ plot_results.py
├─ .gitignore
├─ README.md
└─ requirements.txt
```

## Methods

### Isolation Forest

MWD feature를 표준화한 뒤 Isolation Forest로 이상치를 탐지했습니다. 위험 구간은 연속된 이상 탐지 depth를 구간으로 묶고, 가까운 구간은 병합했습니다.

### Local Outlier Factor

주변 이웃과의 밀도 차이를 이용해 국소적으로 특이한 depth 구간을 탐지했습니다. `n_neighbors`, `contamination`, 병합 거리, 최소 구간 길이를 실험 변수로 두었습니다.

### One-Class SVM

정상 패턴으로부터 벗어난 구간을 탐지하기 위해 One-Class SVM을 비교 모델로 사용했습니다. `gamma`, `nu` 등 모델 파라미터와 후처리 조건을 함께 탐색했습니다.

## Evaluation Approach

1. RMR 파일에서 depth별 RMR 변화량을 계산합니다.
2. RMR이 하락한 구간을 실제 위험 구간의 proxy로 정의합니다.
3. 예측 위험 구간과 실제 위험 구간을 0.5m depth bin 기준으로 비교합니다.
4. Precision, Recall, F1 Score, Accuracy, OMC를 산출합니다.

## Selected Result Notes

자세한 결과는 [docs/results-summary.md](docs/results-summary.md)에 정리했습니다.

핵심적으로, Isolation Forest 실험에서 단일 drilling 계열 feature가 두 현장 모두에서 가장 안정적인 F1 점수를 보였습니다.

## What Is Excluded

다음 파일은 연구실/현장 데이터 및 저작권 문제를 피하기 위해 공개하지 않습니다.

- 원본 MWD/RMR Excel 데이터
- 현장별 전체 결과 Excel 파일
- 논문 PDF, HWP/HWPX 원고, 심사 자료
- 원본 보고서 또는 비공개 연구 자료

이 저장소는 공개 가능한 코드와 실험 요약을 통해 연구 경험을 설명하기 위한 포트폴리오용 재구성입니다.

## Future Work

- 데이터 스키마 예시용 synthetic sample 추가
- CLI 기반 재현 스크립트로 GUI 의존성 축소
- 현장 간 일반화 성능 비교
- time-series segmentation 기반 모델 추가
- 결과 시각화 리포트 자동 생성
