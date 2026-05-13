import tkinter as tk
from tkinter import filedialog, messagebox
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator, AutoLocator
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
import numpy as np

plt.rcParams['font.family'] = 'Times New Roman'

selected_features = []

# 논문 스타일 color map, y축 범위 지정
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

def select_file(title="Select Excel File"):
    return filedialog.askopenfilename(
        title=title,
        filetypes=[("Excel files", "*.xlsx")]
    )

def calculate_omc(tp, fp, fn, fp_cost=1, fn_cost=10):
    return fp * fp_cost + fn * fn_cost

def process_data(file_path, rmr_file_path=None, contamination=0.1):
    if not file_path:
        messagebox.showerror("Error", "Main data file not selected!")
        return None, None, None
    try:
        # 1) 원본 데이터 로딩 & 전처리
        df_new = pd.read_excel(file_path)
        df_new.columns = ["Index", "Boring Speed", "Depth", "Rotation Pressure", "Feed Pressure"]
        df_new.columns = [c.strip().lower() for c in df_new.columns]
        df_new = df_new[1:].reset_index(drop=True).astype(float)

        # 2) RMR 데이터 로딩 & actual risk 계산
        df_rmr = pd.DataFrame(columns=["depth","rmr"])
        if rmr_file_path:
            raw = pd.read_excel(rmr_file_path, header=None)
            raw.columns = raw.iloc[0]
            cleaned = raw[1:].copy()
            cleaned.columns = cleaned.columns.str.strip().str.lower()
            if "굴진심도" in cleaned and "rmr" in cleaned:
                df_rmr = cleaned[["굴진심도","rmr"]].copy()
                df_rmr.columns = ["depth","rmr"]
                df_rmr = df_rmr.dropna().reset_index(drop=True)
        # 항상 actual risk 컬럼 생성
        df_rmr["rmr_diff"]   = df_rmr["rmr"].diff().fillna(0)
        df_rmr["actual risk"] = df_rmr["rmr_diff"] < 0

        # 3) Isolation Forest 예측
        ordered = ["boring speed","rotation pressure","feed pressure"]
        feats = [f for f in ordered if f in selected_features]
        features = df_new[feats + ["depth"]]
        scaled = StandardScaler().fit_transform(features)
        preds  = IsolationForest(contamination=contamination, random_state=42).fit_predict(scaled)
        df_new["risk"] = preds == -1

        # 4) 연속 위험 구간(ranges) 계산
        ranges, start = [], None
        for i, flag in enumerate(df_new["risk"]):
            d = df_new["depth"].iloc[i]
            if flag and start is None:
                start = d
            elif not flag and start is not None:
                ranges.append((start, df_new["depth"].iloc[i-1]))
                start = None
        if start is not None:
            ranges.append((start, df_new["depth"].iloc[-1]))

        # 5) merge_gap_value > 0 이면 병합 로직
        merged = []
        gap = merge_gap_value.get()
        if gap > 0:
            cur = None
            for s, e in ranges:
                if cur is None:
                    cur = [s, e]
                elif s - cur[1] <= gap:
                    cur[1] = e
                else:
                    merged.append(tuple(cur))
                    cur = [s, e]
            if cur:
                merged.append(tuple(cur))
        else:
            merged = ranges

        # 6) min_length_value > 0 이면 길이 필터
        min_len = min_length_value.get()
        if min_len > 0:
            filtered = [r for r in merged if (r[1] - r[0]) >= min_len]
        else:
            filtered = merged

        return df_new, filtered, df_rmr

    except Exception as e:
        messagebox.showerror("Error", f"Data processing failed: {e}")
        return None, None, None

def analyze_performance(filtered_ranges, df_rmr):
    if df_rmr.empty or "actual risk" not in df_rmr:
        return 0, 0, 0, 0, 0
    try:
        grid_size = 0.5
        min_depth = df_rmr["depth"].min()
        max_depth = df_rmr["depth"].max()
        bins = np.arange(min_depth, max_depth + grid_size, grid_size)
        tp = fp = fn = tn = 0

        actual, cur = [], None
        for idx, r in enumerate(df_rmr["actual risk"]):
            d = df_rmr["depth"].iloc[idx]
            if r and cur is None:
                cur = d
            elif not r and cur is not None:
                actual.append((cur, df_rmr["depth"].iloc[idx-1]))
                cur = None
        if cur is not None:
            actual.append((cur, df_rmr["depth"].iloc[-1]))
        ext = actual_expansion.get()
        actual = [(max(0, s - ext), e + ext) for s, e in actual]
        for start in bins:
            end = start + grid_size
            is_act = any(start < ae and end > as_ for as_, ae in actual)
            is_pre = any(start < pe and end > ps for ps, pe in filtered_ranges)
            if is_act and is_pre:       tp += 1
            elif not is_act and is_pre: fp += 1
            elif is_act and not is_pre:fn += 1
            else:                       tn += 1

        precision = tp/(tp+fp)*100 if tp+fp else 0
        recall    = tp/(tp+fn)*100 if tp+fn else 0
        f1        = 2*precision*recall/(precision+recall) if precision+recall else 0
        accuracy  = (tp+tn)/(tp+fp+fn+tn)*100
        omc       = calculate_omc(tp, fp, fn)
        return precision, recall, f1, accuracy, omc

    except Exception:
        return 0, 0, 0, 0, 0
    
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

        ax_rmr = ax_base.twinx()
        ax_rmr.spines['right'].set_position(('axes', axis_offset))
        axes.append(ax_rmr)
        ax_rmr.yaxis.set_major_locator(AutoLocator())
        ax_rmr.plot(df_rmr['depth'], df_rmr['rmr'], color='green', linestyle='--', marker='o', linewidth=1.4, label='RMR')
        ax_rmr.tick_params(axis='y', labelcolor='green')
        ax_rmr.set_ylim(df_rmr['rmr'].min()-10, df_rmr['rmr'].max()+10)
        
        # 예측 위험대 전체
        for s, e in filtered_ranges:
            ax.axvspan(s, e, color='red', alpha=0.25)

        # 원본 actual risk 구간 계산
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

        # ── 확장(expansion)된 actual 구간 생성 ──
        ext = actual_expansion.get()
        expanded_actual = [(max(0, s - ext), e + ext) for s, e in actual]

        # 확장 actual 과 예측이 겹치는 부분만 강조
        for ps, pe in filtered_ranges:
            for s_exp, e_exp in expanded_actual:
                os_ = max(ps, s_exp)
                oe  = min(pe, e_exp)
                if os_ < oe:
                    ax.axvspan(os_, oe, color='magenta', alpha=0.45)

        ax_base.grid(True, which='both', linestyle='--')

        # 여백 재조정: 축 영역 위아래 여유 확보
        plt.tight_layout(rect=[0, 0.30, 1, 0.88])

        # 성능 지표 텍스트
        prec, rec, f1, acc, omc = analyze_performance(filtered_ranges, df_rmr)
        stats = (
            f"Precision: {prec:.1f}%\n"
            f"Recall:    {rec:.1f}%\n"
            f"F1 Score:  {f1:.1f}%\n"
            f"Accuracy:  {acc:.1f}%\n"
            f"OMC:       {omc}\n\n"
            f"Contamination: {contamination_slider.get():.2f}\n"
            f"Actual Expansion: {actual_expansion.get():.2f}\n"
            f"Merge Gap: {merge_gap_value.get():.2f}\n"
            f"Min Length: {min_length_value.get():.2f}"
        )
        fig.text(0.01, 0.04, stats, va='bottom', ha='left', bbox=dict(facecolor='white', edgecolor='black', alpha=0.8))

        # 범례: 그래프 좌측 시작점에서 약간 떨어진 위치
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


def on_select_file():
    global selected_file
    selected_file = select_file("Select Main Boring Data File")
    if selected_file:
        messagebox.showinfo("File Selected", f"Boring Data Loaded: {selected_file}")
        file_label.config(text=f"✅ 천공 파일 선택 완료: {selected_file.split('/')[-1]}")

def on_select_rmr_file():
    global rmr_file
    rmr_file = select_file("Select RMR Data File")
    if rmr_file:
        messagebox.showinfo("File Selected", f"RMR Data Loaded: {rmr_file}")
        rmr_label.config(text=f"✅ RMR 파일 선택 완료: {rmr_file.split('/')[-1]}")

def on_toggle_feature(feature):
    f_lower = feature.lower()
    if f_lower in selected_features:
        selected_features.remove(f_lower)
    else:
        selected_features.append(f_lower)

def on_create_graph():
    if not selected_features:
        messagebox.showwarning("Warning", "Please select at least one boring feature.")
        return
    if selected_file and rmr_file:
        canonical = ["boring speed", "rotation pressure", "feed pressure"]
        selected_features[:] = [f for f in canonical if f in selected_features]
        df_new, filtered_ranges, df_rmr = process_data(
            selected_file, rmr_file,
            contamination=contamination_slider.get()
        )
        if df_new is None:
            return
        create_graph(df_new, filtered_ranges, df_rmr)

root = tk.Tk()
root.title("Boring Data Analyzer")

actual_expansion     = tk.DoubleVar(value=1.0)
merge_gap_value      = tk.DoubleVar(value=0.5)
min_length_value     = tk.DoubleVar(value=0.2)
contamination_slider = tk.DoubleVar(value=0.1)


file_label = tk.Label(root, text="(천공 파일 선택 안됨)")
rmr_label  = tk.Label(root, text="(RMR 파일 선택 안됨)")

tk.Button(root, text="Select Boring Data File", command=on_select_file).pack(pady=5)
file_label.pack()
tk.Button(root, text="Select RMR Data File",    command=on_select_rmr_file).pack(pady=5)
rmr_label.pack()

feature_frame = tk.LabelFrame(root, text="Select Boring Features")
feature_frame.pack(pady=5)
for feat in ["Boring Speed", "Rotation Pressure", "Feed Pressure"]:
    tk.Checkbutton(feature_frame, text=feat,
                   command=lambda f=feat: on_toggle_feature(f)).pack(anchor='w')


tk.Label(root, text="Isolation Forest Contamination: 0.01 - 0.30").pack()
tk.Entry(root, textvariable=contamination_slider, justify='center').pack()
tk.Label(root, text="실제 위험대 전후 확장 거리 (m):").pack()
tk.Entry(root, textvariable=actual_expansion,    justify='center').pack()
tk.Label(root, text="병합 간격(merge gap, m):").pack()
tk.Entry(root, textvariable=merge_gap_value,     justify='center').pack()
tk.Label(root, text="최소 길이 필터(min length, m):").pack()
tk.Entry(root, textvariable=min_length_value,    justify='center').pack()

tk.Button(root, text="Generate Graph", command=on_create_graph).pack(pady=10)
root.mainloop()
