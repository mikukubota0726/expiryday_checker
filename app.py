import streamlit as st
import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore
from datetime import datetime

# ==========================================
# Firebase初期化
# ==========================================

JSON_PATH = 'expiry-checker-2c41f-firebase-adminsdk-fbsvc-f050109889.json'

if not firebase_admin._apps:
    cred = credentials.Certificate(JSON_PATH)
    firebase_admin.initialize_app(cred)

db = firestore.client()

#1 Page setting

st.set_page_config(page_title="賞味期限チェック", layout="centered")
st.title("📦賞味期限チェック")


# 2. セッション状態（再起動までデータを使いまわす仕組み）の初期化
# アプリ起動時に「user_name」セッションがなければ空文字で生成
if "user_name" not in st.session_state:
    st.session_state.user_name = ""

# 3.画面　条件分岐
# 担当者名が未入力の場合
if st.session_state.user_name == "":
    st.subheader("👦 担当者登録")
    # 入力フォーム
    input_name = st.text_input("名前（または社員番号）を入力してください:")

    if st.button("ログインして開始"):
        if input_name.strip() != "":
            #入力内容をsession_state.user_nameに保存
            st.session_state.user_name = input_name
            #更新
            st.rerun()
        else:
            st.error("名前（または社員番号）を入力してください。")

# ログイン済み
else:
    #ログアウトボタン配置
    col1, col2 = st.columns([4, 1])
    with col1:
        st.success(f"ログイン中: {st.session_state.user_name} さん")
    with col2:
        if st.button("変更"):
            st.session_state.user_name = ""
            st.rerun()

    st.divider()

    # ==========================================
    # 商品登録
    # ==========================================

    st.subheader("📃 商品登録")

    with st.form(key="product_form", clear_on_submit=True):
        jancode = st.text_input("商品バーコード（手入力、または将来的にスキャン対応）")
        product_name = st.text_input("商品名")
        location = st.text_input("商品の位置（例: 3番通路、レジ前見切りBOXなど）")

        # 日付選択カレンダーを表示
        expiry_date = st.date_input("賞味期限", value=datetime.today())

        # 送信
        submit_button = st.form_submit_button("登録")

        if submit_button:
            if product_name.strip() == "":
                st.error("商品名は必須項目です。")
            else:
                expiry_str = expiry_date.strftime("%Y-%m-%d")

                product_data = {
                    "jancode": jancode,
                    "name": product_name,
                    "location": location,
                    "expiration_date": expiry_str,
                    "created_at": firestore.SERVER_TIMESTAMP,
                    "updated_by": st.session_state.user_name
                }
                try:
                    # "product"というコレクション（フォルダ）にデータを追加
                    # ドキュメントIDは自動生成
                    db.collection("products").add(product_data)
                    st.success(f"{product_name}を登録しました。")
                except Exception as e:
                    st.error(f"データの登録に失敗しました: {e}")

    st.divider()
    st.subheader("📊 登録商品一覧")

    @st.dialog("⚠️ 削除の確認")
    def confirm_delete_dialog(product_id, product_name):
        st.write(f"本当に「**{product_name}**」を削除しますか？")
        st.write("※この操作は取り消せません。")

        # 削除確認

        col_yes, col_no = st.columns(2)
        with col_yes:
            if st.button("削除", type="primary", use_container_width=True):
                try:
                    # Firebaseから該当ドキュメント削除
                    db.collection("products").document(product_id).delete()
                    st.success("削除しました。")
                    # 画面をrefreshしてリスト更新
                    st.rerun()
                except Exception as e:
                    st.error(f"削除に失敗しました: {e}")
        with col_no:
            if st.button("キャンセル", use_container_width=True):
                st.rerun()

    try:
        # Firebaseからすべての商品データを取得

        products_ref = db.collection("products").order_by("expiration_date")
        docs = products_ref.stream()

        # 取得したデータをPythonのリスト(辞書型の集まり)に変換

        product_list = []
        for doc in docs:
            data = doc.to_dict()
            # データの並び替えや削除での扱いやすさを向上させるためFirebaseドキュメントIDも一緒に保存
            data["id"] = doc.id
            product_list.append(data)
        
        if not product_list:
            st.info("現在、登録されている商品はありません。")
        else:
            # ボタンと一緒にカード形式でデータを配置
            # 表(st.dataframe)内に直接ボタンを配置することは難しいため
            # Streamlitの列(columns)機能で配置

            header_col1, header_col2, header_col3, header_col4 = st.columns([3, 2, 2, 1])
            with header_col1: st.write("**商品名 / 位置**")
            with header_col2: st.write("**賞味期限**")
            with header_col3: st.write("**チェック担当者**")
            with header_col4: st.write("**操作**")
            st.divider()

            st.caption(f"現在の登録件数: {len(product_list)} 件（賞味期限順に並んでいます）")

            #各商品のデータをループ処理によって表示
            for p in product_list:
                col1, col2, col3, col4 = st.columns([3, 2, 2, 1])

                with col1:
                    st.markdown(f"**{p.get('name', '未設定')}**")
                    st.caption(f"📍 {p.get('location', '未設定')}")
                
                with col2:
                    st.write(p.get('expiration_date', ''))
                
                with col3:
                    st.write(p.get('updated_by', ''))

                with col4:
                    # 商品ごとに固有の削除ボタンを作成
                    # keyへIDを代入することで重複を防止
                    if st.button("🗑️", key=f"del_{p['id']}", help="この商品を削除"):
                        confirm_delete_dialog(p['id'], p['name'])

    except Exception as e:
        st.error(f"データの読み込みに失敗しました: {e}")
