# 🏦 은행 경제 시뮬레이터

친구들과 같이 하는 은행·경제 게임입니다. 진행 상황은 Firebase Realtime Database에 저장됩니다.

## 기능
- 회원가입: 일반 회원 / 사업자 회원 (시작 자금 0원)
- 개인계좌(계좌번호)
- 날짜는 실제 시간에 맞춰 모든 회원이 같이 넘어감 (관리자가 하루 길이 설정)
- 대출은 사업자 회원만 (사업자 대출)
- 🃏 포켓몬 카드 상점: 사업자 회원이 실제 카드를 등록(이름·확장팩·등급·상태·사진) → N으로 결제
- 안전거래: 결제금은 보관 → 판매자가 「전달함」 → 구매자가 「받았음」을 누르면 판매자에게 지급 (취소 시 환불)
- 회원끼리 송금 불가 — 돈은 카드를 **결제**할 때만 오갑니다
- 세금: 판매세(자동) + 관리자 세금 징수 → 국고
- 관리자 페이지: 공지, 경제 통제, 회원 관리, 세금·국고, 상품 관리

## 플레이
GitHub Pages를 켜면 `https://ree1203fdsa.github.io/rudwo/` 에서 바로 열 수 있습니다.
(저장소 Settings → Pages → Branch: `main` / `/ (root)` → Save)

## 📱 카드 사진 서버 (휴대폰 · Termux)
카드 **사진만** 휴대폰에 저장되고, 나머지(회원·돈·카드 정보·주문·세금)는 전부 Firebase에 저장됩니다.
사진은 휴대폰의 `Pictures/PokeCards` 폴더(갤러리에서 보임)에 쌓입니다.

Termux에서 처음 한 번:
```sh
pkg install python cloudflared
termux-setup-storage        # 휴대폰 사진 폴더 접근 허용 (팝업에서 허용)
curl -O https://raw.githubusercontent.com/ree1203fdsa/rudwo/main/phone/photo_server.py
```
켤 때마다:
```sh
python photo_server.py
```
- 인터넷 주소(터널)가 자동으로 만들어지고 Firebase에 등록돼서, 친구들 화면에 사진이 바로 보입니다.
- 휴대폰이 꺼지거나 Termux를 종료하면 사진만 안 보입니다 (거래는 계속 가능).
