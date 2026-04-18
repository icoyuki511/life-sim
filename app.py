import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- 1. 基本設定とテーマ ---
st.set_page_config(page_title="LifePlan Insights Pro", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
    <style>
    .main { background-color: #f8f9fa; }
    .stMetric { background-color: #ffffff; padding: 15px; border-radius: 10px; border: 1px solid #e9ecef; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    .stAlert { border-radius: 10px; }
    </style>
    """, unsafe_allow_html=True)

# --- 2. 内部計算ロジック ---
def get_tax_details(gross):
    """累進課税を考慮した手取り推計"""
    if gross <= 0: return 0, 100, "収入なし"
    if gross <= 300: ratio, msg = 0.85, "所得税等の負担が少ない層（約15%）"
    elif gross <= 600: ratio, msg = 0.80, "標準的な税負担（約20%）"
    elif gross <= 1000: ratio, msg = 0.75, "累進課税の影響が顕著（約25%）"
    else: ratio, msg = 0.70, "高い税負担率が適用（約30%）"
    return int(gross * ratio), int(ratio * 100), msg

def get_education_cost(age, edu_type, year_idx, inf_rate):
    """年齢・方針・インフレを考慮した教育費"""
    base = 0
    if 7 <= age <= 12: base = 15 if "私立" in edu_type else 5
    elif 13 <= age <= 15: base = 120 if "中学から私立" in edu_type else 20
    elif 16 <= age <= 18: base = 100 if "高校" in edu_type else 30
    elif 19 <= age <= 22: base = 160 # 大学平均
    return int(base * ((1 + inf_rate / 100) ** year_idx))

# --- 3. サイドバー：パラメータ入力 ---
with st.sidebar:
    st.header("📋 シミュレーション設定")
    
    with st.expander("👤 収入・昇給設定", expanded=True):
        col_m, col_s = st.columns(2)
        my_age = col_m.number_input("本人の年齢", 20, 80, 35)
        sp_age = col_s.number_input("配偶者の年齢", 20, 80, 33)
        my_gross = col_m.number_input("本人年収(額面)", 0, 5000, 700)
        sp_gross = col_s.number_input("配偶者年収(額面)", 0, 5000, 250)
        my_growth = col_m.slider("本人昇給率 (%)", 0.0, 5.0, 1.5)
        sp_growth = col_s.slider("配偶者昇給率 (%)", 0.0, 5.0, 0.5)
        ret_age = st.slider("退職年齢", 55, 75, 65)

    with st.expander("🏘️ 支出・教育設定", expanded=True):
        housing = st.number_input("住居費/年 (ローン・家賃)", 0, 1000, 120)
        fixed_base = st.number_input("夫婦2人の基本生活費/年", 0, 2000, 240)
        child_var = st.number_input("子供1人あたりの生活加算/年", 0, 500, 60)
        
        c_count = st.number_input("子の人数", 0, 5, 2)
        c_ages = [st.number_input(f"第{i+1}子の現在年齢", 0, 25, 5+i*2) for i in range(c_count)]
        edu_opt = st.selectbox("教育方針", ["すべて公立", "高校から私立", "中学から私立", "すべて私立"])

    with st.expander("📈 運用・物価・年金"):
        assets = st.number_input("現在の純資産(万円)", 0, 100000, 500)
        yield_rate = st.slider("運用利回り (%)", 0.0, 10.0, 3.0)
        pension = st.number_input("世帯の想定年金/年", 0, 1000, 280)
        inf = st.slider("インフレ率 (%)", 0.0, 5.0, 1.2)

# --- 4. メイン計算 ---
if 'events_df' not in st.session_state:
    st.session_state.events_df = pd.DataFrame([{"イベント名": "退職金", "年齢": 65, "収支(万円)": 1500}])

results = []
current_bal = assets

for i in range(101 - my_age):
    age = my_age + i
    g_my = my_gross * ((1 + my_growth/100)**i) if age < ret_age else 0
    g_sp = sp_gross * ((1 + sp_growth/100)**i) if (sp_age + i) < ret_age else 0
    
    n_my, _, _ = get_tax_details(g_my)
    n_sp, _, _ = get_tax_details(g_sp)
    p_val = pension if age >= 65 else 0
    
    # 支出計算（固定＋子供変動＋教育）
    active_kids = sum(1 for ca in c_ages if (ca + i) <= 22)
    exp_fixed = (housing + fixed_base) * ((1 + inf/100)**i)
    exp_var = (child_var * active_kids) * ((1 + inf/100)**i)
    exp_edu = sum(get_education_cost(ca + i, edu_opt, i, inf) for ca in c_ages)
    
    ev = st.session_state.events_df[st.session_state.events_df["年齢"] == age]["収支(万円)"].sum()
    
    total_in = n_my + n_sp + p_val
    total_out = exp_fixed + exp_var + exp_edu
    
    y = (yield_rate if age < ret_age else 1.0) if current_bal > 0 else -10.0
    gain = int(current_bal * (y/100))
    current_bal = (current_bal + total_in - total_out + ev) + gain
    
    results.append({
        "年齢": age, "資産残高": int(current_bal), "本人手取り": n_my, "配偶者手取り": n_sp, "年金": p_val,
        "住居・固定": int(exp_fixed), "子供生活加算": int(exp_var), "教育費": exp_edu,
        "臨時": ev, "運用益": gain, "単年収支": int(total_in - total_out + ev)
    })

df = pd.DataFrame(results)

# --- 5. メイン画面表示 ---
st.title("Life Sim")
st.caption("本シミュレーションは概算であり、将来の成果を保証するものではありません。詳細は専門家にご相談ください")

# 概要メトリクス
m1, m2, m3 = st.columns(3)
final_bal = df.iloc[-1]["資産残高"]
m1.metric("100歳時の資産", f"{final_bal:,} 万円", delta=f"{final_bal - assets:+,} 万円")
m2.metric("資産ピーク時", f"{df['資産残高'].max():,} 万円")
shortage = df[df["資産残高"] < 0]
if not shortage.empty:
    m3.error(f"資金ショート: {shortage.iloc[0]['年齢']}歳")
else:
    m3.success("100歳まで安泰です")

# メインチャート
fig = make_subplots(specs=[[{"secondary_y": True}]])
fig.add_trace(go.Scatter(x=df["年齢"], y=df["資産残高"], name="資産残高（左軸）", fill='tozeroy', line=dict(color='#29b5e8', width=3)), secondary_y=False)
fig.add_trace(go.Bar(x=df["年齢"], y=df["本人手取り"]+df["配偶者手取り"]+df["年金"], name="収入（右軸）", marker_color='rgba(40, 167, 69, 0.4)'), secondary_y=True)
fig.add_trace(go.Bar(x=df["年齢"], y=df["住居・固定"]+df["子供生活加算"]+df["教育費"], name="支出（右軸）", marker_color='rgba(220, 53, 69, 0.4)'), secondary_y=True)
fig.update_layout(title="将来の資産と収支の相関推移", hovermode="x unified", barmode='group', height=500, legend=dict(orientation="h", y=1.1, x=1))
st.plotly_chart(fig, use_container_width=True)

# --- 6. 詳細内訳セクション ---
st.divider()
st.header("🔍 年度別の詳細インサイト分析")
target_year = st.select_slider("分析したい年齢を選択", options=df["年齢"].tolist(), value=my_age + 10)
r = df[df["年齢"] == target_year].iloc[0]

c_i, c_e, c_a = st.columns(3)

with c_i:
    st.subheader("収入構造")
    total_i = r['本人手取り'] + r['配偶者手取り'] + r['年金']
    st.metric("実質手取り収入", f"{total_i:,} 万円")
    fig_i = go.Figure(go.Bar(x=[r['本人手取り'], r['配偶者手取り'], r['年金']], y=['本人', '配偶者', '年金'], orientation='h', marker_color='#28a745'))
    fig_i.update_layout(height=180, margin=dict(l=0,r=0,t=0,b=0))
    st.plotly_chart(fig_i, use_container_width=True)

with c_e:
    st.subheader("支出構成比")
    total_e = r['住居・固定'] + r['子供生活加算'] + r['教育費']
    st.metric("総支出", f"{total_e:,} 万円")
    fig_e = go.Figure(data=[go.Pie(labels=['固定・住居', '子供生活', '教育費'], values=[r['住居・固定'], r['子供生活加算'], r['教育費']], hole=.4)])
    fig_e.update_layout(height=180, margin=dict(l=0,r=0,t=0,b=0), showlegend=False)
    st.plotly_chart(fig_e, use_container_width=True)

with c_a:
    st.subheader("資産への影響")
    st.metric("単年キャッシュフロー", f"{r['単年収支']:+,} 万円")
    st.write(f"前年からの運用益: {r['運用益']:+,} 万円")
    if r['単年収支'] + r['運用益'] > 0:
        st.success("資産形成期です")
    else:
        st.warning("資産取崩期です")

# 7. 臨時収支エディタ
with st.expander("📝 臨時ライフイベントの編集"):
    edited = st.data_editor(st.session_state.events_df, num_rows="dynamic")
    if st.button("設定を反映して再計算"):
        st.session_state.events_df = edited
        st.rerun()