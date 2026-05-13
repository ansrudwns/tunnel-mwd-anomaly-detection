from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pandas as pd
import numpy as np
from multiprocessing import Pool, cpu_count, Manager, freeze_support
from sklearn.preprocessing import StandardScaler
import matplotlib.pyplot as plt
import seaborn as sns
import threading
from matplotlib.colors import LinearSegmentedColormap
from sklearn.svm import OneClassSVM

plt.rcParams['font.family'] = 'Times New Roman'

# 전역 변수
rmr_file_path = ""
boring_file_path = ""
rmr_label = None
drill_label = None
actual_expansion_value = 1.0

# 실험 함수
def run_experiment(args):
    (
        features, nu, gamma,
        gui_index, progress_queue,
        boring_path, rmr_path,
        expansion_value,
        merge_gap, filter_min_length
    ) = args

    try:
        df_rmr = pd.read_excel(rmr_path, header=None)
        df_rmr.columns = df_rmr.iloc[0]
        df_rmr = df_rmr[1:].copy()
        df_rmr.columns = df_rmr.columns.str.strip().str.lower()
        df_rmr = df_rmr[["굴진심도", "rmr"]].copy()
        df_rmr.columns = ["depth", "rmr"]
        df_rmr = df_rmr.apply(pd.to_numeric, errors="coerce").dropna().reset_index(drop=True)

        df_new = pd.read_excel(boring_path)
        df_new.columns = ["index", "boring speed", "depth", "rotation pressure", "feed pressure"]
        df_new = df_new[1:].apply(pd.to_numeric, errors="coerce").dropna().reset_index(drop=True)
        df_new.columns = df_new.columns.str.strip().str.lower()
        features = [f.lower() for f in features]
        df_temp = df_new.copy()
        selected = df_temp[features + ["depth"]]
        scaled = StandardScaler().fit_transform(selected)

        # One-Class SVM
        # nu ≈ contamination, gamma='auto' (혹은 필요시 변경)
        model = OneClassSVM(
            kernel='rbf',
            nu=nu,
            gamma=gamma
        )
        preds = model.fit(scaled).predict(scaled)
        df_temp["risk"] = preds == -1

        risky_ranges, current_start = [], None
        for i in range(len(df_temp)):
            if df_temp["risk"].iloc[i]:
                if current_start is None:
                    current_start = df_temp["depth"].iloc[i]
            else:
                if current_start is not None:
                    risky_ranges.append((current_start, df_temp["depth"].iloc[i - 1]))
                    current_start = None
        if current_start is not None:
            risky_ranges.append((current_start, df_temp["depth"].iloc[-1]))
        
        # 병합 조건: gap > 0일 때만 병합 수행
        if merge_gap > 0:
            merged_ranges = []
            current_range = None
            for start, end in risky_ranges:
                if current_range is None:
                    current_range = [start, end]
                elif round(start - current_range[1], 5) <= merge_gap:
                    current_range[1] = end
                else:
                    merged_ranges.append(tuple(current_range))
                    current_range = [start, end]
            if current_range is not None:
                merged_ranges.append(tuple(current_range))
        else:
            merged_ranges = risky_ranges

        # 필터 조건: 길이 > 0일 때만 필터 적용
        if filter_min_length > 0:
            filtered_ranges = [r for r in merged_ranges if r[1] - r[0] >= filter_min_length]
        else:
            filtered_ranges = merged_ranges

        # 실제 위험대 구간 추출
        df_rmr["rmr_diff"] = df_rmr["rmr"].diff().fillna(0)
        df_rmr["actual risk"] = df_rmr["rmr_diff"] < 0

        actual, cur = [], None
        for i, r in enumerate(df_rmr["actual risk"]):
            d = df_rmr["depth"].iloc[i]
            if r and cur is None:
                cur = d
            elif not r and cur is not None:
                actual.append((cur, df_rmr["depth"].iloc[i - 1]))
                cur = None
        if cur is not None:
            actual.append((cur, df_rmr["depth"].iloc[-1]))

        expanded_actual = [(max(0, s - expansion_value), e + expansion_value) for s, e in actual]

        grid_size = 0.5
        bins = np.arange(df_rmr["depth"].min(), df_rmr["depth"].max() + grid_size, grid_size)
        tp = fp = fn = tn = 0
        for start in bins:
            end = start + grid_size
            is_actual_risk = any((start < ae and end > as_) for as_, ae in expanded_actual)
            is_predicted_risk = any((start < r_end and end > r_start) for r_start, r_end in filtered_ranges)

            if is_actual_risk and is_predicted_risk:
                tp += 1
            elif not is_actual_risk and is_predicted_risk:
                fp += 1
            elif is_actual_risk and not is_predicted_risk:
                fn += 1
            else:
                tn += 1

        precision = tp / (tp + fp) * 100 if (tp + fp) else 0
        recall = tp / (tp + fn) * 100 if (tp + fn) else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0
        accuracy = (tp + tn) / (tp + fp + fn + tn) * 100
        omc = fp + fn * 10

        progress_queue.put((gui_index, 100))
        return {
            "Features": "+".join(features),
            "nu": nu,
            "gamma": gamma,
            "Expansion (m)": expansion_value,
            "Merge Gap (m)": merge_gap,
            "Filter Min Length (m)": filter_min_length,
            "Precision": precision,
            "Recall": recall,
            "F1 Score": f1,
            "Accuracy": accuracy,
            "OMC": omc
        }
    except Exception as e:
        progress_queue.put((gui_index, -1))
        return None
def main():
    global rmr_file_path, boring_file_path, rmr_label, drill_label, actual_expansion_value

    def select_rmr_file():
        global rmr_file_path, rmr_label
        rmr_file_path = filedialog.askopenfilename(title="RMR 파일 선택", filetypes=[("Excel files", "*.xlsx")])
        if rmr_file_path:
            rmr_label.config(text=f"RMR 파일: {Path(rmr_file_path).name}")

    def select_boring_file():
        global boring_file_path, drill_label
        boring_file_path = filedialog.askopenfilename(title="천공 데이터 파일 선택", filetypes=[("Excel files", "*.xlsx")])
        if boring_file_path:
            drill_label.config(text=f"천공 데이터 파일: {Path(boring_file_path).name}")

    def start_experiment():
        if not rmr_file_path or not boring_file_path:
            messagebox.showerror("오류", "RMR 파일과 천공 데이터 파일을 모두 선택해주세요.")
            return

        cpu_total = cpu_count()
        process_count = 2
        manager = Manager()
        progress_queue = manager.Queue()

        popup = tk.Toplevel()
        popup.title("실험 진행 상황")
        canvas = tk.Canvas(popup)
        scrollbar = tk.Scrollbar(popup, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)
        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        feature_sets = [
            ["boring speed"], ["rotation pressure"], ["feed pressure"],
            ["boring speed", "rotation pressure"], ["boring speed", "feed pressure"],
            ["rotation pressure", "feed pressure"], ["boring speed", "rotation pressure", "feed pressure"]
        ]

        # ν (nu) – 이상치 비율 상한 (0<nu≤1)
        nu_list    = [0.05, 0.10, 0.20]

        # γ (gamma) – RBF 커널 폭 (1/피처수 기본값 대신 숫자 실험)
        gamma_list = [0.01, 0.10, 1.00]

        merge_gaps = [0.0, 0.5, 1.0]           # 병합 거리 조합 (0 포함)
        filter_min_lengths = [0.0, 0.2]    # 필터 길이 조합 (0 포함)
        expansions = [1.0, 1.2, 1.4]

        param_combinations = [
           (features, nu, gamma, exp, gap, min_len)
            for features in feature_sets
            for nu         in nu_list
            for gamma      in gamma_list    
            for exp        in expansions
            for gap        in merge_gaps
            for min_len    in filter_min_lengths
        ]
        widgets, args_list = [], []
        for i, (features, nu, gamma, exp, gap, min_len) in enumerate(param_combinations):
            # nu, gamma 두 변수를 올바르게 언패킹하여 사용
            label = tk.Label(
                scrollable_frame,
                text=f"{'+'.join(features)} | nu={nu:.2f} | γ={gamma:.3f} | Gap={gap}, Len={min_len}, Exp={exp}"
            )
            bar = ttk.Progressbar(scrollable_frame, length=300)
            label.grid(row=i, column=0, sticky="w")
            bar.grid(row=i, column=1, pady=2)
            widgets.append(bar)
            args_list.append((
                features,      # 특징 리스트
                nu,            # contamination 대신 nu
                gamma,         # 새로 추가된 gamma
                i,             # GUI 인덱스
                progress_queue,
                boring_file_path,
                rmr_file_path,
                exp,           # expansion
                gap,           # merge_gap
                min_len        # filter_min_length
            ))

        def poll_progress():
            try:
                while not progress_queue.empty():
                    index, value = progress_queue.get_nowait()
                    if 0 <= index < len(widgets):
                        widgets[index]["value"] = value
            except:
                pass
            popup.after(200, poll_progress)

        def finish_and_save(results_list):
            valid_results = [r for r in results_list if r is not None]
            if not valid_results:
                messagebox.showerror("실패", "❌ 유효한 결과가 없습니다.")
                return

            df_results = pd.DataFrame(valid_results)
            df_results.to_excel("parallel_experiment_results.xlsx", index=False)
            best_precision = df_results.loc[df_results["Precision"].idxmax()]
            best_recall = df_results.loc[df_results["Recall"].idxmax()]
            best_f1 = df_results.loc[df_results["F1 Score"].idxmax()]
            best_accuracy = df_results.loc[df_results["Accuracy"].idxmax()]
            best_omc = df_results.loc[df_results["OMC"].idxmin()]
            summary_df = pd.DataFrame([best_precision, best_recall, best_f1, best_accuracy, best_omc],
                                      index=["Best Precision", "Best Recall", "Best F1 Score", "Best Accuracy", "Lowest OMC"])
            summary_df.to_excel("best_performance_summary.xlsx")

            custom_cmap = LinearSegmentedColormap.from_list(
                "yellow_red", [ "#ffeb9c", "#f26c1e", "#d41121", "#8c0017",]
            )

            x_vars = [
                "nu", 
                "gamma",
                "Expansion (m)",
                "Merge Gap (m)",
                "Filter Min Length (m)"
            ]
            vmin, vmax = 60, 100

            for x in x_vars:
                # feature별 최고 F1 상위 5개만 추출
                top_rows = []
                for feat, grp in df_results.groupby("Features"):
                    tmp = grp.groupby(x)["F1 Score"].max().reset_index()
                    best5 = tmp.sort_values("F1 Score", ascending=False).head(5)
                    best5["Features"] = feat
                    top_rows.append(best5)
                top_df = pd.concat(top_rows, ignore_index=True)

                pivot = top_df.pivot(index="Features", columns=x, values="F1 Score")
                order = [
                    "boring speed",                     # 단일
                    "rotation pressure",
                    "feed pressure",
                    "boring speed+feed pressure",                # 2-중 조합
                    "boring speed+rotation pressure",
                    "rotation pressure+feed pressure",
                    "boring speed+rotation pressure+feed pressure"        # 3-중 조합
                ]
                pivot = pivot.reindex(order)
                plt.figure(figsize=(max(10, pivot.shape[1] * 1.5), 6))
                ax = sns.heatmap(
                    pivot,
                    annot=True,
                    fmt=".1f",
                    cmap=custom_cmap,
                    vmin=vmin, vmax=vmax,
                    cbar_kws={
                        "label": "F1 Score (%)",
                        "ticks": np.arange(vmin, vmax + 1, 10)
                    }
                )
                ax.collections[0].colorbar.ax.tick_params(labelsize=9)
                plt.title(f"F1 Score Heatmap  |  X: {x}")
                plt.tight_layout()

                safe = (x.lower()
                        .replace(" ", "_")
                        .replace("(", "")
                        .replace(")", "")
                        .replace("/", "_"))
                plt.savefig(f"f1_heatmap_{safe}.png", dpi=300)
                plt.close()
            messagebox.showinfo("완료", "✅ 실험 완료! 결과가 저장되었습니다.")

        def run_all():
            try:
                with Pool(processes=process_count) as pool:
                    result_list = pool.map(run_experiment, args_list)
                finish_and_save(result_list)
            except Exception as e:
                messagebox.showerror("실험 중단", f"❌ 오류 발생: {e}")

        poll_progress()
        threading.Thread(target=run_all).start()

    root = tk.Tk()
    root.title("📊 병렬 자동 실험 실행기")

    tk.Button(root, text="천공 데이터 파일 선택", command=select_boring_file).pack(pady=5)
    drill_label = tk.Label(root, text="천공 데이터 파일: (선택 안됨)")
    drill_label.pack()

    tk.Button(root, text="RMR 파일 선택", command=select_rmr_file).pack(pady=5)
    rmr_label = tk.Label(root, text="RMR 파일: (선택 안됨)")
    rmr_label.pack()

    tk.Label(root, text="\n실험을 시작하려면 아래 버튼을 클릭하세요").pack()
    ttk.Button(root, text="실험 시작", command=start_experiment).pack(pady=10)

    root.mainloop()

if __name__ == "__main__":
    freeze_support()
    main()
