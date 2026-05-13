import tkinter as tk
from tkinter import filedialog, messagebox
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import AutoLocator
import numpy as np
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import StandardScaler

plt.rcParams['font.family'] = 'Times New Roman'

feature_ylims = {
    "boring speed": (0, 0.07),
    "rotation pressure": (0, 200),
    "feed pressure": (0, 200)
}
color_map = {
    "boring speed": ("black", "Boring Speed (m/s)"),
    "rotation pressure": ("red",   "Rotation Pressure (bar)"),
    "feed pressure": ("blue",     "Feed Pressure (bar)")
}

selected_file = None
rmr_file = None
selected_features = []

def select_file(title="Select Excel File"):
    return filedialog.askopenfilename(title=title, filetypes=[("Excel files", "*.xlsx;*.xls")])

def calculate_omc(tp, fp, fn, fp_cost=1, fn_cost=10):
    return fp * fp_cost + fn * fn_cost

def process_data(file_path, rmr_path, contamination, n_neighbors):
    if not file_path:
        messagebox.showerror("Error", "Boring data file not selected!")
        return None, None, None
    try:
        # 천공 데이터 로드 및 컬럼명 매핑
        df_new = pd.read_excel(file_path)
        df_new.columns = ["Index", "Boring Speed", "Depth", "Rotation Pressure", "Feed Pressure"]
        df_new.columns = [c.strip().lower() for c in df_new.columns]
        df_new = df_new[1:].astype(float)

        # RMR 데이터 로드 및 전처리
        df_rmr = pd.DataFrame(columns=["depth", "rmr"])
        if rmr_path:
            raw = pd.read_excel(rmr_path, header=None)
            raw.columns = raw.iloc[0]
            cleaned = raw[1:].copy()
            cleaned.columns = cleaned.columns.str.strip().str.lower()
            if {"rmr", "굴진심도"} <= set(cleaned.columns):
                df_rmr = cleaned[["굴진심도", "rmr"]].copy()
                df_rmr.columns = ["depth", "rmr"]
                df_rmr = df_rmr.apply(pd.to_numeric, errors="coerce").dropna().reset_index(drop=True)

        # 선택 피처 확인
        ordered = ["boring speed", "rotation pressure", "feed pressure"]
        features = [f for f in ordered if f in selected_features]
        if not features:
            messagebox.showerror("Error", "Select at least one feature!")
            return None, None, None

        # LOF 이상치 탐지
        feats_df = df_new[features + ["depth"]]
        scaled = StandardScaler().fit_transform(feats_df)
        preds = LocalOutlierFactor(n_neighbors=int(n_neighbors), contamination=contamination).fit_predict(scaled)
        df_new["risk"] = preds == -1

        # 예측 위험 구간 추출
        ranges, start = [], None
        for i, is_risk in enumerate(df_new["risk"]):
            d = df_new["depth"].iloc[i]
            if is_risk and start is None:
                start = d
            elif not is_risk and start is not None:
                ranges.append((start, df_new["depth"].iloc[i-1]))
                start = None
        if start is not None:
            ranges.append((start, df_new["depth"].iloc[-1]))

        # 병합
        merge_gap = merge_gap_value.get()
        if merge_enabled.get() and merge_gap > 0:
            merged, cur = [], None
            for s, e in ranges:
                if cur is None:
                    cur = [s, e]
                elif s - cur[1] <= merge_gap:
                    cur[1] = e
                else:
                    merged.append(tuple(cur)); cur = [s, e]
            if cur:
                merged.append(tuple(cur))
        else:
            merged = ranges

        # 필터
        min_len = min_length_value.get()
        if filter_enabled.get() and min_len > 0:
            filtered_ranges = [r for r in merged if r[1] - r[0] >= min_len]
        else:
            filtered_ranges = merged

        # 실제 위험대 산정
        if not df_rmr.empty:
            df_rmr["rmr_diff"] = df_rmr["rmr"].diff().fillna(0)
            df_rmr["actual risk"] = df_rmr["rmr_diff"] < 0

        return df_new, filtered_ranges, df_rmr

    except Exception as e:
        messagebox.showerror("Error", f"Data processing failed: {e}")
        return None, None, None

def analyze_performance(filtered_ranges, df_rmr):
    grid = 0.5
    min_d, max_d = df_rmr["depth"].min(), df_rmr["depth"].max()
    bins = np.arange(min_d, max_d + grid, grid)
    actual, cur = [], None
    for i, r in enumerate(df_rmr["actual risk"]):
        d = df_rmr["depth"].iloc[i]
        if r and cur is None:
            cur = d
        elif not r and cur is not None:
            actual.append((cur, df_rmr["depth"].iloc[i-1])); cur = None
    if cur is not None:
        actual.append((cur, df_rmr["depth"].iloc[-1]))
    ext = actual_expansion.get()
    expanded_actual = [(max(0, s-ext), e+ext) for s, e in actual]

    tp = fp = fn = tn = 0
    for s in bins:
        e = s + grid
        pred_flag = any((s < pe and e > ps) for ps, pe in filtered_ranges)
        act_flag  = any((s < ae and e > as_) for as_, ae in expanded_actual)
        if pred_flag and act_flag: tp += 1
        elif pred_flag and not act_flag: fp += 1
        elif not pred_flag and act_flag: fn += 1
        else: tn += 1

    precision = tp/(tp+fp)*100 if tp+fp else 0
    recall    = tp/(tp+fn)*100 if tp+fn else 0
    f1_score  = 2*precision*recall/(precision+recall) if precision+recall else 0
    accuracy  = (tp+tn)/(tp+fp+fn+tn)*100
    omc       = calculate_omc(tp, fp, fn)
    return precision, recall, f1_score, accuracy, omc

def create_graph(df_new, filtered_ranges, df_rmr=None):
    if df_rmr is None or df_rmr.empty:
        messagebox.showerror("Error", "No RMR data available for graph.")
        return
    try:
        depth = df_new['depth']
        fig, ax_base = plt.subplots(figsize=(10, 6))
        ax_base.yaxis.set_major_locator(AutoLocator())
        axis_offset = 1.0
        axes = [ax_base]
        for idx, feature in enumerate(selected_features):
            f_lower = feature.lower()
            color, label = color_map.get(f_lower, ('gray', f_lower))
            if idx == 0:
                ax = ax_base
            else:
                ax = ax_base.twinx()
                ax.spines['right'].set_position(('axes', axis_offset))
                axis_offset += 0.05
                axes.append(ax)
            ax.yaxis.set_major_locator(AutoLocator())
            ax.plot(depth, df_new[f_lower], color=color, linewidth=0.8, label=label)
            ax.tick_params(axis='y', labelcolor=color)
            if f_lower in feature_ylims:
                ax.set_ylim(*feature_ylims[f_lower])

        # RMR 라인
        ax_rmr = ax_base.twinx()
        ax_rmr.spines['right'].set_position(('axes', axis_offset))
        axes.append(ax_rmr)
        ax_rmr.yaxis.set_major_locator(AutoLocator())
        ax_rmr.plot(df_rmr['depth'], df_rmr['rmr'], color='green', linestyle='--', marker='o', linewidth=1.4, label='RMR')
        ax_rmr.tick_params(axis='y', labelcolor='green')
        ax_rmr.set_ylim(df_rmr['rmr'].min()-10, df_rmr['rmr'].max()+10)
        
        # 예측 위험대 영역
        for s, e in filtered_ranges:
            ax_base.axvspan(s, e, color='red', alpha=0.25)

        # 실제 위험대 산정 및 확장
        actual, cur = [], None
        for i, r in enumerate(df_rmr['actual risk']):
            d = df_rmr['depth'].iloc[i]
            if r and cur is None:
                cur = d
            elif not r and cur is not None:
                actual.append((cur, df_rmr['depth'].iloc[i-1]))
                cur = None
        if cur is not None:
            actual.append((cur, df_rmr['depth'].iloc[-1]))
        ext = actual_expansion.get()
        expanded_actual = [(max(0, s - ext), e + ext) for s, e in actual]

        # 예측과 실제 위험대가 겹치는 부분
        for ps, pe in filtered_ranges:
            for s_exp, e_exp in expanded_actual:
                os_ = max(ps, s_exp)
                oe  = min(pe, e_exp)
                if os_ < oe:
                    ax_base.axvspan(os_, oe, color='magenta', alpha=0.45)

        ax_base.grid(True, which='both', linestyle='--')
        plt.tight_layout(rect=[0, 0.30, 1, 0.88])

        # 성능지표
        precision, recall, f1, accuracy, omc = analyze_performance(filtered_ranges, df_rmr)
        stats = (
            f"Precision: {precision:.1f}%\n"
            f"Recall:    {recall:.1f}%\n"
            f"F1 Score:  {f1:.1f}%\n"
            f"Accuracy:  {accuracy:.1f}%\n"
            f"OMC:       {omc}\n\n"
            f"Contamination: {contamination_slider.get():.2f}\n"
            f"Neighbors (k): {n_neighbors_slider.get()}\n"
            f"Actual Expansion: {actual_expansion.get():.2f}\n"
            f"Merge Gap: {merge_gap_value.get():.2f}\n"
            f"Min Length: {min_length_value.get():.2f}"
        )
        fig.text(0.01, 0.02, stats, va='bottom', ha='left', bbox=dict(facecolor='white', edgecolor='black', alpha=0.8))

        # 범례
        handles, labels = [], []
        for ax in axes:
            h, l = ax.get_legend_handles_labels()
            handles += h; labels += l
        legend = ax_base.legend(handles, labels,
                                 loc='upper left',
                                 bbox_to_anchor=(0, 1.13),
                                 ncol=len(handles),
                                 columnspacing=0.5,
                                 handletextpad=0.2,
                                 labelspacing=0.2,
                                 frameon=True,
                                 borderaxespad=0.4)
        legend.get_frame().set_facecolor('white')
        legend.get_frame().set_edgecolor('black')
        legend.get_frame().set_alpha(0.8)

        plt.show()
    except Exception as e:
        plt.close('all')
        messagebox.showerror("Error", f"Failed to generate graph: {e}")

root = tk.Tk()
root.title("Boring Data Analyzer")
actual_expansion = tk.DoubleVar(value=1.0)
contamination_slider = tk.DoubleVar(value=0.1)
n_neighbors_slider = tk.IntVar(value=20)
merge_gap_value = tk.DoubleVar(value=0.5)
min_length_value = tk.DoubleVar(value=0.2)
merge_enabled = tk.BooleanVar(value=True)
filter_enabled = tk.BooleanVar(value=True)

file_label = tk.Label(root, text="(천공 파일 선택 안됨)")
rmr_label = tk.Label(root, text="(RMR 파일 선택 안됨)")

# 파일 선택 버튼
tk.Button(root, text="Select Boring Data File", command=lambda: on_select_file()).pack(pady=5)
file_label.pack()
tk.Button(root, text="Select RMR Data File", command=lambda: on_select_rmr_file()).pack(pady=5)
rmr_label.pack()

# 피처 선택
feat_frame = tk.LabelFrame(root, text="Select Boring Features")
feat_frame.pack(pady=5)
for feat in ["Boring Speed", "Rotation Pressure", "Feed Pressure"]:
    tk.Checkbutton(feat_frame, text=feat, command=lambda f=feat.lower(): on_toggle_feature(f)).pack(anchor='w')

# 옵션 입력
tk.Checkbutton(root, text="병합 활성화", variable=merge_enabled).pack()
tk.Checkbutton(root, text="최소 길이 필터 적용", variable=filter_enabled).pack()

tk.Label(root, text="Contamination (0.01-0.30):").pack()
tk.Entry(root, textvariable=contamination_slider, justify='center').pack()

# N Neighbors 입력
tk.Label(root, text="Number of Neighbors (k):").pack()
tk.Entry(root, textvariable=n_neighbors_slider, justify='center').pack()

tk.Label(root, text="실제 위험대 전후 확장 거리 (m):").pack()
tk.Entry(root, textvariable=actual_expansion, justify='center').pack()

tk.Label(root, text="병합 간격(merge gap, m):").pack()
tk.Entry(root, textvariable=merge_gap_value, justify='center').pack()

tk.Label(root, text="최소 길이 필터(min length, m):").pack()
tk.Entry(root, textvariable=min_length_value, justify='center').pack()

tk.Button(root, text="Generate Graph", command=lambda: on_create_graph()).pack(pady=10)

def on_select_file():
    global selected_file
    selected_file = select_file("Select Boring Data File")
    if selected_file:
        file_label.config(text=f"✅ 천공 파일: {selected_file.split('/')[-1]}")

def on_select_rmr_file():
    global rmr_file
    rmr_file = select_file("Select RMR Data File")
    if rmr_file:
        rmr_label.config(text=f"✅ RMR 파일: {rmr_file.split('/')[-1]}")

def on_toggle_feature(feature):
    if feature in selected_features:
        selected_features.remove(feature)
    else:
        selected_features.append(feature)

def on_create_graph():
    if not selected_features:
        messagebox.showwarning("Warning", "Select at least one feature.")
        return
    if not (selected_file and rmr_file):
        messagebox.showwarning("Warning", "Select both files.")
        return
    df_new, filtered_ranges, df_rmr = process_data(
        selected_file, rmr_file,
        contamination=contamination_slider.get(),
        n_neighbors=n_neighbors_slider.get()
    )
    if df_new is not None:
        create_graph(df_new, filtered_ranges, df_rmr)

root.mainloop()
