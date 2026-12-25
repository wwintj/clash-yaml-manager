# Clash YAML Manager

適合部署在 Ubuntu VPS 上的輕量級 Clash/Mihomo YAML 節點管理面板。

可上傳現有 YAML，也可直接使用內建預設 YAML。新節點輸入支援 VMess / VLESS / Trojan / Shadowsocks / Hysteria2（`vmess://` / `vless://` / `trojan://` / `ss://` / `hysteria2://` / `hy2://`）；Generate 預設 Replace 會替換 `proxies`、清理舊節點引用並補齊策略組；明確選擇 Merge 可保留來源節點並追加本次新節點，產生新的 Clash/Mihomo 設定檔。

<!-- RELEASE:START -->
**Latest Stable: [v1.12.0](https://github.com/wwintj/clash-yaml-manager/releases/tag/v1.12.0)**
<!-- RELEASE:END -->

main 是開發分支；以下安裝、升級與卸載預設只使用 GitHub Latest Stable Release，API 失敗不會退回 main。只有明確指定 `--channel main` 才使用開發通道，測試命令見下方「開發通道與測試」。

Hysteria2 / HY2 自 Stable v1.4.0 起提供，維持既定支援範圍；目前的輸入契約與實測限制見 [Hysteria2 Protocol](docs/HYSTERIA2_PROTOCOL.md)，歷史發布前驗收記錄見 [Hysteria2 Final Audit](docs/HYSTERIA2_FINAL_AUDIT_REPORT.md)。

正式版本以頁首 Latest Stable 為準；功能驗收過程與限制見 [開發報告](docs/V1_1_DEVELOPMENT.md)。

---

## 一鍵管理／安裝／升級／卸載

在 Ubuntu / Debian VPS 上直接執行以下任一命令（均預設解析最新 Stable Release，失敗不會自動退回 main）：

### 一鍵管理選單（推薦：安裝／升級／卸載／狀態／HTTPS 整合入口）

<!-- MANAGE:START -->
```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-manage.sh | sudo bash
```
<!-- MANAGE:END -->

開啟互動式選單，依數字鍵即可完成安裝、升級、卸載、查看服務狀態與近期日誌、重新啟動服務或檢查受管 HTTPS 狀態。安裝或升級完成後會在本機自動註冊捷徑命令 `cym`，之後登入 VPS 直接執行 `sudo cym`（或直接指定子命令，如 `sudo cym update`、`sudo cym status`、`sudo cym restart`）即可管理。

### 一鍵安裝

<!-- INSTALL:START -->
```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-install.sh | sudo bash
```
<!-- INSTALL:END -->

安裝時會提示輸入：

- Web 連接埠，預設 `8899`
- Web 管理密碼：只要求非空；單字元、中文、符號及前後空格均按原值儲存為雜湊。

安裝完成後開啟 `http://你的VPS_IP:連接埠`（例如 `http://1.2.3.4:8899`）。

### 一鍵升級

<!-- UPDATE:START -->
```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-update.sh | sudo bash
```
<!-- UPDATE:END -->

適用於已經安裝過的 VPS。升級保留 `/opt/clash-yaml-manager/` 下的 `.env`（非認證設定）、`defaults/default.yaml`、`uploads/`、`outputs/`、`backups/`、`logs/` 與 `state/`；舊密碼安全遷入雜湊認證狀態。

### 一鍵卸載

<!-- UNINSTALL:START -->
```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-uninstall.sh | sudo bash
```
<!-- UNINSTALL:END -->

遠端一鍵卸載使用與安裝／升級相同的 Stable Release 校驗與 Deployment Guard（避免與正在執行的升級競爭），即使本機 `/opt/clash-yaml-manager` 安裝不完整也可安全清理。若本機檔案完整，也可離線執行：

```bash
sudo bash /opt/clash-yaml-manager/uninstall.sh
```

卸載腳本會停止服務、停用開機自動啟動、刪除 systemd service，並詢問是否刪除專案目錄。保留目錄時也保留服務帳戶與所有權。選擇刪除目錄時，預設備份 `backups/`、`outputs/`、`defaults/default.yaml`、`state/` 和 `.env` 至 root 私有目錄；只有安裝標記核對成功且沒有殘留程序，才移除本專案的 `clashyaml` 帳戶。

---

## 功能與文件

v1.6.0 在既有 Full YAML Diff Preview、Generate Merge、Trojan、Shadowsocks、Hysteria2 / HY2、External Sources、Automatic Refresh、Health、Policy、GeoIP、Settings、HTTPS 輔助工具、Telegram Notifications 與 Fixed Subscriptions 管理體驗的基礎上，加入動態國家組與 Default 主選擇器排序改善。

固定訂閱管理支援搜尋、Active / Disabled 狀態篩選、六種排序與結果數量，顯示外部來源數量、Endpoint Health 與 Proxy Health 摘要，並提供清楚的 Copy URL 回饋及響應式行動版排版。普通安裝／升級使用 Latest Stable；正式可用範圍以其 Release Notes 為準。

v1.6.0 功能範圍：內建預設 YAML 不再預建 HK/TW/SG/JP/US/KR 六個國家組，改由實際節點動態建立；Default 的主選擇器依序列出真實節點、實際存在的國家組、`🚀 手动切换` 與 DIRECT。節點保持輸入／來源彙整順序，國家組保持首次出現順序；Custom 排序保持原契約。新安裝 v1.6.0 使用新模板，既有安裝升級仍保留 `defaults/default.yaml`，不會自動換用新模板。正式版本以頁首 Latest Stable 為準；詳見 [預設 YAML 國家組](docs/DEFAULT_YAML_COUNTRY_GROUPS.md)。

[Hysteria2 Final Audit](docs/HYSTERIA2_FINAL_AUDIT_REPORT.md)、[v1.3 Final Audit](docs/V1_3_FINAL_AUDIT_REPORT.md) 與 [v1.2 歷史審計](docs/FINAL_AUDIT_REPORT.md) 保留各階段的歷史驗收記錄。

| 功能 | 行為與文件 |
| --- | --- |
| Generate / Preview | [Replace（預設）／Merge](docs/MERGE_MODE.md)、VMess/VLESS/Trojan/Shadowsocks/Hysteria2 新輸入、可編輯國家／名稱預覽、[Full YAML Diff Preview](docs/YAML_DIFF_PREVIEW.md)、預設 30 天／可選 keep 本機草稿及預設 24 小時 `/t/` 臨時連結 |
| [Fixed Subscriptions](docs/FIXED_SUBSCRIPTIONS.md) | 儲存 Default / Custom YAML 與節點；未變更 prefix 或執行 Regenerate / Delete 時，固定 `/s/<prefix>-fs_<secret>` 保持穩定，不受臨時清理影響；v1.5.0 提供搜尋、狀態篩選、六種排序、來源數量、Health 摘要、Copy URL 回饋與響應式管理排版，詳見 [Fixed UX](docs/FIXED_SUBSCRIPTIONS_UX.md) |
| [External Sources](docs/EXTERNAL_SOURCES.md) | 合併 Manual、Remote URL、Uploaded；Clash YAML / Raw / Base64，last-good cache |
| [Automatic Refresh](docs/AUTO_REFRESH.md) | Remote Source 預設 Off，七檔間隔、獨立 timer、失敗退避及有限歷史 |
| [Endpoint Health](docs/NODE_HEALTH.md) | 預設 Off；Manual / Automatic TCP reachability，三次失敗為 Unhealthy，保留 YAML 節點 |
| [Full Proxy Health](docs/PROXY_HEALTH.md) | 預設 Off；SSH 管理的 Mihomo v1.19.31 執行 HTTPS probe；amd64 v1/v2/v3 依 CPU 能力選擇，另支援 arm64 |
| [Automatic Health](docs/AUTOMATIC_HEALTH.md) | 獨立健康 timer，每輪最多 4 個 Endpoint、1 個 Proxy 作業；不更新來源 |
| [Policy Engine](docs/POLICY_ENGINE.md) | Country / Selected Special Groups：Preserve（預設）、Select、URL-Test、Fallback、round-robin Load-Balance |
| [Health-aware Policy](docs/HEALTH_AWARE_POLICY.md) | 預設 Off；僅保守排除新鮮且三次失敗的 Proxy 候選，候選不足時 fail-open；頂層節點保留 |
| [GeoIP](docs/GEOIP.md) | 預設 Off；Manual → Name → GeoIP → Unknown，操作員提供離線 MMDB，只查公共字面 IP，無 DNS／下載 |
| [Settings](docs/SETTINGS.md) | 登入後的 Overview / GeoIP / Health / Runtime / Notifications；GET 唯讀本機狀態，不執行探測或系統命令 |
| [HTTPS assistant](docs/HTTPS.md) | 可選 SSH/root Nginx + Certbot Webroot；普通安裝保持 HTTP，管理模式 Gunicorn 僅綁 loopback |
| [Telegram Notifications](docs/NOTIFICATIONS.md) | 預設 Off；自動掃描事故／恢復邊界每輪最多一則清理後彙總，無持久佇列或自動重送 |

Fixed 舊 registry v1–v5 只在記憶體補入新功能預設，合法修改才寫入 v6；既有 Health v1 讀作 v2，Off / Manual 不會變成 Automatic。更新保留 token、已提交 YAML、來源快取與獨立狀態。普通安裝不下載 Mihomo、GeoIP 資料庫或申請憑證，也不聯絡 Telegram。

Web UI 只提供繁體中文介面（不再提供英文介面或語言切換），使用共用字型、控制項與響應式排版，並區分主導覽、次要 tabs、主要操作與緊湊工具按鈕。可用版本以頁首 Latest Stable 為準；[設計契約](docs/UI_CONSISTENCY.md)、[第一輪驗證](docs/UI_CONSISTENCY_REPORT.md)與[密度精修驗證](docs/UI_DENSITY_REFINEMENT_REPORT.md)記錄範圍及限制。

v1.7.0 功能範圍聚焦管理介面精修：Phase 1 將登入頁收斂為支援密碼管理器的 `Password`／`Sign in` 入口，保留可見的錯誤與狀態訊息；Phase 2 將登入後標題、帳戶動作與主導覽整合為緊湊的應用程式標頭，移除靜態 dashboard 資訊；Phase 3 精簡登入後的全域回饋，移除 `ERROR LOG`／`SUCCESS` 呈現標題，單條錯誤直接顯示、多條保留清單，維持訊息語義、escaping 與 accessibility。認證、CSRF、rate limiting、session、routes 與業務功能維持原有行為；正式可用版本以頁首 Latest Stable 為準。

v1.8.0 功能範圍新增有限長期登入、提交前 CSRF 更新、可選保留策略與離線備份安全工具；修正 `POST /process` HTTP 400 頁面的 Generate YAML 主導覽狀態。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.8.1 為節點連結相容性修正版：VLESS 分享連結的 `flow`（例如 `xtls-rprx-vision`）會寫入節點，Reality + Vision 節點可正常連線；VMess／VLESS 的 gRPC 與 H2 傳輸會產生 `grpc-opts`（`grpc-service-name`）及 `h2-opts`（`host`、`path`）；手動輸入與外部 Raw／Base64 來源中，備註含 `|` 的連結（例如 `#HK | 01`）可正確解析。Trojan、Shadowsocks、Hysteria2 的輸入契約不變。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.8.2 為穩定性修正版：Trojan 連結接受常見客戶端匯出的 `fp`、`alpn`、`allowInsecure`／`insecure` 與 `headerType=none`；外部來源抓取可改試其他已核准位址，並拒絕 HTTPS 降級為 HTTP 的重新導向；臨時連結 tombstone 設上限；依賴加上主版本上限；推送 main 與 Pull Request 會自動執行完整驗證。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.9.0 新增離線恢復工具的開發預覽（見下方「離線恢復工具（開發預覽）」），並修正 VLESS／VMess 分享連結的 H2、HTTP 偽裝、HTTPUpgrade 與 XHTTP 傳輸對應及 VLESS `allowInsecure`，以及備份工具在共用上層目錄有其他程式寫入時誤報 `BACKUP_CHANGED` 的問題。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.10.0 將 Web UI 與 Telegram 通知全面改為繁體中文介面（不再提供英文介面），產生的 YAML、策略組名稱、訂閱連結與 API 回應欄位維持不變。

v1.10.1 為穩定性、安全與部署修正版：外部 Raw／Base64 訂閱會略過狀態行與不支援協定並顯示計數警告，不再因單行而整份失敗；自動重新整理隔離單一訂閱的本機狀態錯誤；自訂 YAML 以錨點共用 `proxies` 清單的策略組不再混入彼此節點；GeoIP 讀取改用共享鎖；完整代理探測依逾時與節點數動態計算每批預算（15 秒逾時大面積失敗不再誤報引擎錯誤）；修正 VLESS／Trojan 查詢參數 `+` 號保真、`splithttp` 對應 `xhttp`、拒絕不支援傳輸及 `CN2`／`CN2-GT`／`AI`／`TG` 國家偵測誤判；內建 Bootstrap 5.3.3 與 CSP／安全回應標頭、強化登入雜湊防阻塞、`/change-password` 限速與 NAT64 SSRF 阻擋，並修正修改密碼視窗誤關、安裝重試、升級失敗回報與還原中繼資料、卸載保留預設 YAML，以及離線備份／恢復工具對實際執行檔與舊狀態檔的相容性。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.11.0 補齊遠端一鍵卸載腳本 `remote-uninstall.sh`（與 `remote-install.sh`、`remote-update.sh` 同源產生，預設解析最新 Stable Release、透過 `/dev/tty` 確認並持有 Deployment Guard），在 README 頂部集中展示一鍵安裝／升級／卸載三組命令；同時為 `install.sh` 與 `update.sh` 加入 Python ≥ 3.10 預檢與自動選擇（支援 `CLASH_PYTHON`、`python3.13`–`python3.10` 與 `/opt/python` 獨立安裝，升級時遇到舊版 Python < 3.10 的 `venv` 會於備份後自動重建，並拒絕 `/root` 下無法供 `clashyaml` 存取的直譯器）。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.12.0 全面精簡 Web UI（單列緊湊頁首、首屏聚焦批次節點與「產生 YAML」、將低頻進階選項與使用說明收進可折疊區塊並依狀態動態摘要、生成結果改為按需置頂呈現，並升級為現代極簡深色視覺與「設定 → 總覽」唯讀一鍵維運命令複製列）；新增整合式互動管理選單 `remote-manage.sh`（與其餘遠端腳本同源產生、預設鎖定 Stable Release）與本機快捷命令 `sudo cym`（安裝／升級自動註冊、刪除安裝目錄時自動安全清理）。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

v1.12.1 更新內建預設模板 `defaults/default.yaml` 規則集：完整保留既有的 22 個功能策略組、動態國家分組與連接埠／DNS 設定，移除舊模板中重複出現在 `🌍 国外媒体` 下的 62 條 AI 規則、補齊最新 AI 平台（如 `antigravity`、`grok.com`、`clau.de`、`geminiweb-pa`、`notebooklm-pa`）與海外／直連／廣告過濾規則，並無損去除 175 條完全重複行（共 10,585 條規則）。既有安裝升級仍維持不覆寫既有 `defaults/default.yaml` 的保護契約。正式可用版本以頁首 Latest Stable 及 Release Notes 為準。

[長期登入與 CSRF](docs/SESSION_LIFETIME.md)：私人 `.env` 的 `SESSION_LIFETIME_DAYS` 預設 30、可設 1–3650 天，Cookie／簽章期限一致且活動續期，Runtime 顯示生效值。登出會清除目前瀏覽器的工作階段 Cookie，密碼或 Secret Key 變更會撤銷全部既有工作階段；已登入表單／Parse／Diff 在明確提交前取得 fresh CSRF token，不背景續命或重送拒絕的 POST。瀏覽器可能限制 Cookie 保存時間，不保證閒置 3650 天仍登入。

[資料保留策略](docs/RETENTION_POLICY.md)：Upload／Generated Output／Web Overlay Backup 各自選擇 `timed` 或 `keep`，預設及舊 hours／days fallback 保留，Runtime 提示 keep 的磁碟容量責任。`/t/` 授權仍有限、可撤銷，與檔案保存分離；Fixed lifecycle 不變。Generate 草稿可明確勾選 `Keep draft until I clear it`，預設仍 30 天；只存於本機瀏覽器，節點 URL 可能包含憑證，需留意共用裝置。

離線備份工具包含唯讀 [Audit](docs/BACKUP_READINESS.md)、[Manifest v1 Verifier](docs/BACKUP_MANIFEST_V1.md)、[Snapshot Writer](docs/BACKUP_WRITER.md)、固定 `updater-sidecar-v1` allowlist 的 [Collector](docs/BACKUP_COLLECTOR.md) 與獨立私人 [Trust Anchor Catalog](docs/BACKUP_CATALOG.md)。明列來源 ownership／role、stored metadata、exclusions、資源與身份清理邊界；`FULL_TREE` 只表示提供的 representation 全樹，不是整台 VPS。Manifest digest 需保護來源及獨立保存，不從可修改 Snapshot 自行補造信任。

Updater 的 [Shared Deployment Guard](docs/DEPLOYMENT_GUARD.md) 保護新版 direct／remote 入場至最終 metadata；[verified Sidecar](docs/BACKUP_UPDATER_SIDECAR.md) **預設 OFF**，首次正式升級維持 OFF。OPTIONAL／STRICT 需明確 opt-in、精確 `CLASH_BACKUP_EXTERNAL_WRITERS_QUIET=YES`，並通過後段真正 quiet／ownership／disk gates；非法設定在部署副作用前拒絕。Sidecar 僅從已完成的離線 legacy subset 收集，**Legacy Backup、venv 與人工 rollback 材料保留**。不忽略全域安全／IO 失敗，不自動刪除不確定物件或舊備份，也不自動 restore。僅完成合成開發驗收，production／完整 VPS consistency／Restore 尚未證明；歷史 macOS Verifier 拒絕碼差異仍為 `ROOT_CAUSE_UNKNOWN`。[整合評估](docs/BACKUP_UPDATER_INTEGRATION_PLAN.md)與[時間限制盤點](docs/TIME_LIMIT_INVENTORY.md)保留詳細契約及歷史證據。

### 離線恢復工具（開發預覽）

自 v1.9.0 起，以下離線恢復工具隨程式碼一併提供，但仍在開發中，沒有接入安裝、升級或 Web UI，也不會自動執行。工具須從獨立、可信的 checkout 執行，來源必須是操作者另外準備、已停止寫入的離線副本；工具不直接讀取正在運行的安裝，也不執行備份內的程式，不做 Restore Apply 或 Prune，不代表 production 已可恢復。

- [Managed Recovery Package](docs/MANAGED_RECOVERY_PACKAGE.md)：獨立的 `managed-upgrade-v1` 離線 Package 格式、私人 Blob Writer 與基礎內容 Verifier，保存 venv link metadata。Writer 只寫入固定的 root 私人目錄；同機私人 Record 不等於異地災難復原。
- [唯讀檢視與恢復前提](docs/RECOVERY_INSPECTION.md)：不依賴 Flask 或備份 venv 的 List、Verify、Status 與合成目標 Dry-run，並列出 ABI、依賴、State 相容性及擴充 metadata 等尚未證明的條件；恢復計畫仍不可執行。
- [唯讀相容性評估](docs/RECOVERY_ASSESSMENT.md)：區分可信工具觀測、Package 已驗證資料、Release 證據與合成聲明，排除明顯的 Runtime／State 不相容。可完成的評估目前一律是 `ASSESSMENT_BLOCKED`，原因包括 Package 無法獨立證明是同一台主機、未捕獲擴充 metadata、Runtime closure 未知及 Restore Apply 未實作；`RUNTIME_REQUIREMENTS_READY`、`RESTORE_PLAN_READY` 與 `RESTORE_PROVEN` 均為 false。

唯讀檢視與相容性評估不寫入 Package、Record 或 Target。唯讀檢視的私人目錄競態測試已在 GitHub Actions 的 Ubuntu root 環境通過；三者的正式 Linux 原生驗收都尚未完成，也都未在真實 VPS 上驗收。

---

## 當前版本與指定版本

```bash
cat /opt/clash-yaml-manager/VERSION
```

安裝/升級/卸載可指定已發布的 stable tag（以下 X.Y.Z 替換為目標版本）：

```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-install.sh | sudo bash -s -- --version vX.Y.Z
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-update.sh | sudo bash -s -- --version vX.Y.Z
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-uninstall.sh | sudo bash -s -- --version vX.Y.Z
```

相同版本提示 `Already up to date.`；降級預設拒絕，必須另加 `--allow-downgrade`。舊安裝沒有 VERSION 時走保留資料的遷移流程。安裝需要互動終端輸入連接埠與隱藏密碼；bootstrap 使用 python3、curl，不要求 jq 或 git。詳見 [發布與部署](docs/RELEASE.md)。

## 常用命令

```bash
systemctl status clash-yaml-manager
systemctl restart clash-yaml-manager
systemctl stop clash-yaml-manager
journalctl -u clash-yaml-manager -f
tail -f /opt/clash-yaml-manager/logs/app.log
```

如果使用預設連接埠 `8899` 且啟用了 UFW：

```bash
ufw allow 8899/tcp
ufw reload
```

---

## Releases

正式版本由根目錄 `VERSION` 管理；發布流程自動更新上方 metadata 與 [CHANGELOG](CHANGELOG.md)。維護者執行 `python3 scripts/release.py patch --dry-run`，通過後執行 `python3 scripts/release.py patch` 即完成版本、commit、annotated tag、push 和 GitHub Release。細節見 [自動發布](docs/RELEASE_AUTOMATION.md)。

---

## 手動安裝

如果想先把專案上傳到 VPS，再手動安裝：

```bash
cd /root/clash-yaml-manager
sed -i 's/\r$//' install.sh uninstall.sh update.sh
chmod +x install.sh uninstall.sh update.sh
sudo bash install.sh
```

---

## 節點輸入格式

Web 頁面支援批次輸入節點，每行一個：

```text
COUNTRY|NAME|URI
NAME|URI
URI
```

範例：

```text
US|tim|vmess://xxxx
TW|TW55|vmess://xxxx
JP|JP2|vless://xxxx
HK|GIA|vmess://xxxx
```

節點輸入支援三種格式混用。手動指定的 COUNTRY 優先；否則從 NAME、URI fragment / VMess ps remark 識別。缺名稱時產生確定性的 Node-01 等名稱。URI 備註可包含 `|`，從第一個受支援協定開頭的欄位起整段視為連結。VLESS 保留 `flow`，VMess／VLESS 的 gRPC／H2／HTTP 偽裝／HTTPUpgrade／XHTTP（含 `splithttp`）會轉成 Mihomo 對應的傳輸選項並拒絕不支援的傳輸（例如 `kcp`、`quic`），VLESS 的 `allowInsecure` 會對應 `skip-cert-verify`，VLESS／Trojan 查詢參數保留字面 `+`。新 URI 輸入支援 VMess / VLESS / Trojan / Shadowsocks / Hysteria2；Trojan TCP / WS、TLS/SNI 與密碼規則見 [Trojan Protocol](docs/TROJAN_PROTOCOL.md)。Shadowsocks 的 SIP002 userinfo／legacy Base64、cipher／password 保真與拒絕 plugin 規則見 [Shadowsocks Protocol](docs/SHADOWSOCKS_PROTOCOL.md) 及 [驗收報告](docs/SHADOWSOCKS_PROTOCOL_REPORT.md)。Hysteria2 / HY2 自 Stable v1.4.0 起提供，輸入、連接埠跳躍、obfs 及匯入限制見 [Hysteria2 Protocol](docs/HYSTERIA2_PROTOCOL.md)，[歷史驗收報告](docs/HYSTERIA2_PROTOCOL_REPORT.md) 保留發布前記錄。這是支援的新輸入協定範圍，不代表支援所有 Clash proxy 類型。

「產生 YAML」頁提供 **預覽 YAML 變更**。它用最新輸入及同一個產生流程，在登入後顯示完整 unified YAML diff；不建立 output、backup 或臨時連結，也不儲存 diff 草稿。使用 Custom YAML 時需選取實際檔案；檔案過大會明確拒絕預覽，仍可正常 Generate。詳見 [功能及限制](docs/YAML_DIFF_PREVIEW.md) 與 [受控驗收](docs/YAML_DIFF_PREVIEW_REPORT.md)。

「產生 YAML」的 **節點更新模式** 預設 **取代現有節點**；明確選 **與現有節點合併** 會保持來源 proxies 順序，再依提交順序追加新節點。Custom 保留已有引用的追加契約；v1.6.0 的 Default 主 selector 使用上方的明確排序。同名會報錯，不覆蓋、不改名、不按連線去重。新節點加入一般組、所選 Special Groups 及本次國家組；顯式自動 Policy 仍依既有 contract 只用本次新候選。Merge 僅限 Generate，Fixed 仍為 Replace；新輸入仍只解析 VMess/VLESS/Trojan/Shadowsocks/Hysteria2，來源已存在的其他類型可原樣保留。Diff 使用同一個模式；詳見 [Merge Mode](docs/MERGE_MODE.md) 與 [驗收報告](docs/MERGE_MODE_REPORT.md)。

點選 **解析節點** 查看名稱、國家、協定、就緒／警告／錯誤狀態和來源。修改輸入後顯示「變更尚未解析」。預覽可修改國家／名稱，修改立即儲存；「套用修改」或「解析節點」更新預覽。手動指定的國家優先，重新排序未修改的輸入不會遺失手動修正。直接 Generate 也會解析最新內容，不要求先 Parse。重複名稱或無效 URI 是 Error，阻止生成。

支援完整 249 個 ISO 國家/地區，使用同一份[離線資料](docs/COUNTRY_DATA.md)。輔助多節點和預覽的搜尋欄支援 ISO、英文、中文和別名；國家名稱以繁體中文顯示，常用國家置頂；例如 tai 找 Taiwan / Thailand，美 找美國，JP 找日本。預設只依據旗幟、保守的名稱/代碼和城市別名，不使用 DNS，並避免把常見線路／用途字詞（`CN2`、`CN2-GT`、`AI`、`TG`）誤判為中國、危地馬拉、安圭拉或多哥（完整國名、國旗與手動 `CODE|` 仍有效）。明確啟用 GeoIP 後，名稱未識別的公共字面 IP 可使用操作員提供的離線 MMDB；手動國家及名稱判斷仍優先。衝突或不明名稱為 **🌐 未知**，顯示警告但仍可產生，加入 **🌐 其他节点**。只為本次存在的國家建立策略組，保留來源 YAML 既有組。

## 草稿

Batch、全部 Auxiliary rows、Policy Options、YAML source、Node Update Mode 和 Preview 手動修正自動儲存到同一瀏覽器、同一網站 origin 的 localStorage，預設保留最後儲存後 30 天；勾選 **保留草稿，直到我手動清除** 才跳過本機 age expiry，瀏覽器仍可能清除資料。提交前同步儲存；重新整理、登出再登入、session / CSRF 失效後可恢復，顯示「草稿已還原」。沒有模式欄位的舊草稿恢復為 Replace。成功生成不清空；**清除草稿** 需確認，清除後模式回到 Replace。

不儲存上傳 YAML 的內容；恢復 Custom YAML 時必須重新選檔，不會靜默使用預設 YAML。CSRF 保護仍在；JavaScript 啟用時在明確操作前刷新 token，失敗不提交、不重送 POST，保留當前輸入。Session 過期需登入後恢復；JavaScript 停用時仍可重新整理恢復草稿。

草稿含分享連結，儲存在瀏覽器本機且未加密；共用裝置用完請按「清除草稿」。停用儲存、容量不足或瀏覽器清除資料會影響恢復，儲存失敗會顯示提示。更換網域或連接埠不會跨 origin 恢復草稿。

---

## 可選 HTTPS / Nginx

普通安裝及升級保持 HTTP，不會自動安裝 Nginx / Certbot 或申請憑證。可在
Debian/Ubuntu VPS 以 SSH/root 執行 `sudo bash /opt/clash-yaml-manager/httpsctl.sh setup --domain example.com --email admin@example.com`。
先配置 DNS 和公開 TCP 80/443；工具不修改防火牆或 DNS。成功後 Gunicorn 仍以
clashyaml 執行，綁定 127.0.0.1；Nginx 使用 Certbot Webroot HTTPS，覆寫轉發標頭。

`httpsctl.sh status` 為唯讀；`disable` 驗證所有權與 drift 後恢復原部署設定，
保留憑證及 Certbot 帳戶。「設定 → 執行環境」僅顯示安全元資料及執行設定，沒有
Web 部署按鈕。完整流程、私有備份、回滾和限制見 [HTTPS 文件](docs/HTTPS.md)
及 [受控驗收報告](docs/HTTPS_REPORT.md)。**REAL HTTPS VPS: NOT RUN**。

## 可選 Telegram 通知

「設定 → 通知」提供預設關閉的 Telegram 通知。儲存 `<BOT_TOKEN>` 和
數字 `<CHAT_ID>` 後，可明確傳送測試通知；儲存本身不連網。憑據只存在私有
0600 通知狀態，頁面不回填 Token，目的地以遮罩顯示。

自動來源更新、Endpoint / Full Proxy Health 和 scheduler 故障只在事故／恢復
邊界通知，每次掃描至多一則；訊息以繁體中文撰寫，只含清理後的訂閱名稱和彙總數量。
Telegram 失敗不影響 YAML、健康結果或排程；無持久佇列及自動重送。
啟用後會把這些資料傳到 Telegram。設定、隱私、備份及限制見
[Notifications 文件](docs/NOTIFICATIONS.md) 和 [受控驗收報告](docs/NOTIFICATIONS_REPORT.md)。
**REAL TELEGRAM NOTIFICATION: NOT RUN**。

## 功能說明

- 可以上傳現有 Clash/Mihomo YAML，也可以不上傳，直接使用內建預設 YAML。
- Generate 預設 Replace 刪除舊節點；明確 Merge 保留來源節點並追加新節點。
- Replace 清理舊節點引用；Merge 保留已有引用，同名或無效引用會拒絕。
- 目前 Stable 支援 `vmess://`、`vless://`、`trojan://`、`ss://`、`hysteria2://` 與 `hy2://`；Hysteria2 / HY2 自 v1.4.0 起納入 Stable，維持既定輸入子集。保留來源其他 proxy 類型不等於支援其 URI 輸入。
- 自動為節點名稱加入國旗。
- 自動把節點加入通用策略組和對應國家 / 地區策略組。
- 可選加入 Netflix、YouTube、AI、Telegram、TikTok、HBO、Disney+、X/Twitter 等特殊策略組。
- Generate 產生 `/t/<16 位隨機 ID>` 臨時連結，預設 24 小時有效；顯示臨時連結到期時間（UTC）及「下載 YAML／複製臨時連結／清除草稿」。舊 `/s/` 仍相容。
- 產生 YAML 時顯示處理提示。
- 內建瀏覽器 favicon，開啟面板時瀏覽器標籤頁會顯示圖示。
- 盡量保留原設定裡的 `rules`、`rule-providers`、`dns`、`proxy-groups` 和其他自訂欄位。
- 上傳、輸出、備份、日誌分目錄儲存。
- 日誌不會記錄完整節點連結、UUID 或密碼。

---

## 專案結構

```text
clash-yaml-manager/
├── VERSION / CHANGELOG.md / requirements*.txt
├── app.py
├── install.sh / update.sh / uninstall.sh
├── remote-install.sh / remote-update.sh / remote-uninstall.sh
├── mihomoctl.sh / mihomo-manifest.json / httpsctl.sh
├── core/
│   ├── parser.py / generator.py / yaml_utils.py / countries.py
│   ├── yaml_diff.py / node_update.py
│   ├── security.py / rate_limit.py / subscriptions.py / temporary_links.py
│   ├── state.py / envfile.py / migrate.py / install_info.py / version.py
│   ├── fixed_subscriptions.py / fixed_sources.py / fixed_views.py
│   ├── source_fetch.py / source_parser.py / source_errors.py
│   ├── auto_refresh.py / refresh_schedule.py
│   ├── node_health.py / node_probe.py / node_identity.py
│   ├── proxy_health.py / mihomo_manager.py / mihomo_probe.py
│   ├── auto_health.py / health_schedule.py / health_policy.py / policy_engine.py
│   ├── geoip.py / geoip_store.py / settings_views.py / settings_status.py
│   ├── https_manager.py / https_metadata.py / deployment_config.py
│   └── notifications.py / notification_events.py / telegram.py / retention.py
├── scripts/                 # release.py, remote_lifecycle.py, build_bootstraps.py, deploy-common.sh
├── defaults/default.yaml
├── static/                  # favicon、內建 Bootstrap 5.3.3、Generate / Fixed / Policy JS 與 CSS
├── templates/               # Generate、Fixed、Settings 及功能 partials
├── tests/
└── docs/
```

執行後會自動建立：

```text
uploads/
outputs/
backups/
logs/
state/
```

---

## 安全建議

- 密碼只要求非空，不強制長度或複雜度；請自行選擇合適密碼。
- 不建議長期把管理面板直接暴露在公網。
- 推薦透過可選 Nginx HTTPS、Tailscale、WireGuard 或 SSH 隧道訪問。管理模式綁定 Gunicorn 到 loopback，僅在單層可信代理後啟用轉發標頭信任。
- `/s/`、`/t/` 及簽名下載 URL 都是持有者憑據；Fixed 表單有意顯示自己的 URL 和來源設定。不要分享面板內容、來源 URL 或包含節點的 YAML。
- 啟用 Telegram 後會傳送清理後的訂閱名稱與彙總至 Telegram；憑據及私有備份仍需保密。GeoIP 資料庫由操作員提供；Mihomo 只經 SSH 管理。可選功能預設 Off。
- 如果啟用 HTTPS，可以在 `/opt/clash-yaml-manager/.env` 中設定：

```text
COOKIE_SECURE=true
DOWNLOAD_URL_SCHEME=https
DOWNLOAD_BASE_URL=https://你的網域
TRUST_PROXY_HEADERS=true
UPLOAD_RETENTION_HOURS=1
OUTPUT_RETENTION_HOURS=24
CLEANUP_INTERVAL_HOURS=1
BACKUP_RETENTION_DAYS=7
```

`DOWNLOAD_BASE_URL` 優先於其他 URL 設定。新安裝的 `DOWNLOAD_URL_SCHEME` 預設留空，依請求協定產生連結：直接透過 IP:PORT 存取時使用 HTTP。只透過單層可信 Nginx HTTPS 代理存取時，才設定 `TRUST_PROXY_HEADERS=true`，由 Nginx 覆寫 `X-Forwarded-For`、`X-Forwarded-Proto`、`X-Forwarded-Host` 和 `X-Forwarded-Port`，並限制外部直接連到 Gunicorn。直接存取時維持 `false`，不信任使用者傳入的轉發標頭。

升級保留原 `.env`：如果舊安裝是直接 HTTP，卻已有 `DOWNLOAD_URL_SCHEME=https`，請手動改為空值或 `http` 並重啟服務。固定 `SECRET_KEY` 必須在所有 worker 間一致，且不能隨意更換，否則既有簽名訂閱和 session 會失效。

POST 表單與解析 API 使用 Flask-WTF 有限 CSRF 保護；已認證且同源的明確操作可先刷新 token，失敗保留輸入且不自動重送 POST。登出只接受 POST。Web 介面內建 Bootstrap 5.3.3，不依賴外部 CDN，並回應 `Content-Security-Policy`（`script-src 'self'`）、`X-Frame-Options: DENY` 與 `X-Content-Type-Options: nosniff`。Session 使用 HttpOnly、SameSite=Lax，登入時清除舊狀態；預設 30 天滑動有效，`SESSION_LIFETIME_DAYS` 可設 1–3650，活動請求延長 Cookie／簽章的共同期限。HTTPS 部署需 `COOKIE_SECURE=true`；瀏覽器仍可能提早清除 Cookie。

新安裝只將 Werkzeug PBKDF2-SHA256（1,000,000 次）密碼雜湊存入 `state/auth.json`，不將明文或 Base64 密碼寫入 `.env`。所有 worker 每次認證都讀取共享檔案，修改密碼後立即生效，無需重啟；其他瀏覽器的舊 session 在下一次請求時失效。runtime 不修改 `.env`。只更新程式而略過升級腳本時，可以從舊環境憑據初始化 state，但仍需管理員完成 `.env` 清理。

登入與 `/change-password` 驗證目前密碼共用跨 worker 的 `state/login_attempts.json` 限速，預設 600 秒內失敗 5 次即封鎖該 IP 900 秒，回傳 HTTP 429 與 `Retry-After`；成功後清除該 IP 紀錄。密碼雜湊在鎖外執行並限制跨 worker 並行，避免登入洪泛佔滿 worker、拖慢 `/s/` 訂閱。可用 `LOGIN_MAX_FAILURES`、`LOGIN_WINDOW_SECONDS`、`LOGIN_LOCKOUT_SECONDS` 覆蓋。只採用 `request.remote_addr`（可信代理模式下由 ProxyFix 解析），不自行相信 X-Forwarded-For。共用 IP 的使用者也會共用限額。

systemd 使用專用 `clashyaml:clashyaml`，無登入 shell。程式、預設 YAML、venv 由 root 擁有，服務唯讀；五個 runtime 目錄由服務擁有、mode 700，檔案 mode 600。`.env` 由 root 管理、mode 600，由 systemd 讀取後傳入環境。服務設定 `UMask=0077`、`NoNewPrivileges=true`、`PrivateTmp=true`；若使用低於 1024 的連接埠，只授予綁定低連接埠所需 capability。

新輸出檔名為 `tim_YYYYMMDD_N_<128-bit nonce>.yaml`，V2 短鏈使用 128-bit HMAC。刪除後再生成會得到新隨機 identity，原地址不會因序號重設而讀到新輸出。歷史 8/12 hex 簽名只相容舊檔名，新檔不接受弱 token；完整 64 hex 下載 token 仍可使用。訂閱地址屬於持有者憑據，請勿公開；改管理密碼不撤銷訂閱地址，刪除對應輸出可以撤銷。詳細設計與驗收限制見 [Phase 2](docs/PHASE2.md)。

預設上傳保留 **1 小時**、輸出 **24 小時**、Web Overlay Backup **7 天**；各自的 `UPLOAD_RETENTION_POLICY`／`OUTPUT_RETENTION_POLICY`／`BACKUP_RETENTION_POLICY` 預設 `timed`，明確 `keep` 跳過對應目錄的 age cleanup，須自行管理磁碟容量。啟動/請求可觸發 cleanup，跨 worker 鎖與 `state/.last_cleanup` 保證預設每小時最多掃描一次；沒有背景 daemon，無請求時實體檔案留到下次觸發。`/t/` 獨立檢查到期時間，檔案尚未刪除也回傳 404；`TEMP_LINK_LIFETIME_HOURS` 可設 1–87600 的有限整數小時，未設定沿用原 Output lifetime，不追溯更新既有 link。上傳刪除不影響已生成輸出。Logs 獨立，state/auth.json 等狀態不進入檔案清理。

HOURS 配置優先；未配置時 UPLOAD / OUTPUT 回退舊 `FILE_RETENTION_DAYS`，cleanup 回退 `CLEANUP_INTERVAL_DAYS`。升級保留舊 `.env` 的值；要改成新預設，加入上方三個 HOURS 設定並重啟。無效或非正值回退安全預設，不因歷史配置格式而啟動失敗。備份獨立使用 `BACKUP_RETENTION_DAYS`（或優先 `BACKUP_RETENTION_HOURS`），預設 7 天。

`state/temporary_links.json` 原子保存 ID → filename / created_at / expires_at。到期或刪除清掉映射內容並保留 ID tombstone，禁止歷史 ID 重新綁定；自 v1.8.2 起最多保留 10,000 筆 tombstone，避免狀態檔無限增長。請保留這份 state，不要刪除或回滾；ID 使用 secrets 的 96-bit 隨機數。新下載按鈕同樣使用 `/t/`，有效期一致。歷史 `/s/v2...`、legacy `/s/...`、`/sub/`、完整簽名下載仍在檔案存在時按原規則有效，其實體刪除受輸出清理控制。完整 URL 尊重 DOWNLOAD_BASE_URL / request host，保留 HTTP 非標準連接埠。

## 升級保護與回滾

已有安裝請使用 `update.sh` 或 `remote-update.sh`；`install.sh` 會先詢問連接埠與密碼再複製檔案，拒絕覆蓋已有 `.env` 或認證狀態的安裝，首次安裝在寫入 `.env` 前中斷或依賴失敗後可直接重試。本地升級必須從獨立的新版本原始碼目錄執行，不能在 `/opt/clash-yaml-manager` 原地執行。`remote-update.sh` 使用獨立臨時目錄，下載失敗不執行升級。

新版 direct／remote updater 先取得共同 Deployment Guard，並在副作用前驗證 Sidecar opt-in 設定；預設 OFF，沒有 Sidecar 收集。升級前會檢查原始碼語法、既有 `.env`、連接埠、固定 SECRET_KEY 及必要工具；備份程式、`mihomo-manifest.json`、templates、static、部署腳本與共用 helper、requirements、venv、`.env`、預設 YAML、帳戶標記和原 systemd service。備份放在腳本輸出的 `/root/clash-yaml-manager-update-backup-*` 私有目錄。接著更新依賴並 `pip check`，再確認專用帳戶、停止服務、備份既有 state，先提交認證雜湊再原子刪除舊憑據，然後複製程式、修復所有權與權限、daemon-reload、重啟並檢查本機 HTTP 回應；若在共用函式內失敗會印出回滾說明，且若重啟或健康檢查失敗會還原本次寫入的 `INSTALLATION.json`，避免重跑 `remote-update.sh` 誤報已為最新。備份 venv 需要額外磁碟空間。依賴仍在現有 venv 更新，失敗可能部分改動依賴；尚未實作完整 staging 或自動回滾。

新版的安裝與升級會等待應用就緒：在約 30 秒期限內每秒重試公開的 `/healthz`，只有 HTTP 200 且 systemd active 才報告完成。失敗會顯示服務狀態與最近日誌，升級備份保留供手動回滾。v1.0.2 未包含此修復；新版執行環境需 Python ≥3.10（Gunicorn ≥25.1.0、maxminddb ≥3.2.0）。若系統預設為較舊版本（例如 Debian 11 的 Python 3.9），安裝與升級會在預檢階段提前攔截並提示解法，亦會自動偵測 `CLASH_PYTHON`、`python3.10`–`python3.13` 或裝於 `/opt/python` 的獨立 Python 並在升級備份後自動重建舊 `venv`。

失敗時不要重新執行安裝。依照輸出的備份目錄手動回滾：

1. 先停止 refresh / health timer 和 oneshot，再停止 `clash-yaml-manager`，避免備份或恢復時仍有寫入。
2. 恢復備份中的應用程式檔案和目錄；將目前 `venv` 移到另一個保留目錄，再把備份 `venv` 放回原安裝路徑。
3. 核對備份 `.env` 和 `defaults/default.yaml`；回到舊版 root 服務時必須恢復含舊憑據的備份 `.env`。回到支援 state 的版本時，優先保留最新 state；恢復舊 state 會回復舊密碼版本，可能讓舊 session 再次有效。
4. 核對並恢復備份中的 app、refresh 和 health 共五個 unit（舊版本沒有的新增 unit 須移除）；執行 `systemctl daemon-reload` 和 `systemctl restart clash-yaml-manager`。
5. 檢查 `systemctl status`、日誌和原本訪問地址。保留 `uploads/outputs/backups/logs/state`，不用刪除它們。若舊 root 服務寫入過資料，往後再次升級要重新修復 runtime 所有權。升級備份可能包含舊明文/Base64 密碼，僅供 root 復原，確認穩定後按自己的保留政策處理。完整步驟見 [Phase 2 遷移](docs/PHASE2.md#e-migration)。

## 開發通道與測試

**main 是開發通道，不建議用於一般正式部署。**
Stable 仍是預設；`--channel stable` 與不帶 channel 參數相同。開發通道必須明確選擇，不會因 main 有更新而自動切換。

全新測試 VPS 安裝當前 main（需要互動終端輸入連接埠和管理密碼）：

```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-install.sh | sudo bash -s -- --channel main
```

已有測試 VPS 升級到當前 main：

```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-update.sh | sudo bash -s -- --channel main
```

先解析 `refs/heads/main` 的完整 SHA，再下載該 SHA 的歸檔，絕不在解析後下載移動中的 main 分支。CLI 顯示 Channel、Resolved commit、Base version 和 Installed build。VERSION 保持原值；Web footer 顯示例如 `v1.0.2-dev+a9c2d10` 和低調的 DEV / Development Build。

安裝中繼資料位於 `/opt/clash-yaml-manager/INSTALLATION.json`：channel、base_version、完整 commit、tag、installed_at（UTC）和 source。使用原子寫入，root 擁有、644 可供服務讀取；只含公開 build 身分，不含憑據，不寫 `.env`。保留原有 auth、temporary-link state、預設 YAML、runtime 資料及服務權限模型。升級備份會包含此檔。

通道切換規則：

| 操作 | 行為 |
|---|---|
| stable → main | 明確 `--channel main` 即允許，不再詢問 yes |
| main → main | 比較 commit SHA；相同為 Already up to date，不看 VERSION 是否相同 |
| main → 較新 stable（例如 1.1.0） | 普通 remote-update 即可回到 stable |
| main → 同 base version 或更舊 stable | 預設拒絕；只有 `--channel stable --allow-downgrade` 明確允許 |
| stable → 較舊 stable | 仍需要 `--allow-downgrade` |

`--version vX.Y.Z` 仍只指定 Stable Release，不可與 `--channel main` 合用。不支援任意分支名。尚未發布較新 Stable 時，返回舊 Stable 的明確命令為：

```bash
curl -fsSL https://raw.githubusercontent.com/wwintj/clash-yaml-manager/main/remote-update.sh | sudo bash -s -- --channel stable --allow-downgrade
```

降級許可不代表舊程式理解新 state；不宣稱 v1.2 狀態可安全供 v1.1.1 使用，須保留舊程式及匹配的協調備份，沒有反向遷移。不要刪除 INSTALLATION.json 來繞過檢查。沒有中繼資料的歷史安裝沿用 VERSION；直接從本機原始碼執行 install/update 則標為 `-local`，不冒用上一次 main commit。完整規則見 [部署文件](docs/RELEASE.md)。

## 開發驗證

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m compileall -q app.py core scripts tests
for script in install.sh remote-install.sh update.sh remote-update.sh uninstall.sh remote-uninstall.sh httpsctl.sh mihomoctl.sh scripts/deploy-common.sh; do
  bash -n "$script"
done
```

Node 可用時 pytest 也會執行草稿與搜尋 JS 測試（可單獨 `node tests/test_draft.js`）。如有 shellcheck，另執行 `shellcheck install.sh remote-install.sh update.sh remote-update.sh uninstall.sh remote-uninstall.sh httpsctl.sh mihomoctl.sh scripts/deploy-common.sh`。測試使用臨時資料，包含真實 YAML 全量 round trip、下載、訂閱及並發輸出；部署腳本測試使用 systemctl/curl/pip 替身，不能取代 Ubuntu systemd 驗收。

Generate 支援 Replace（預設）／Merge，Fixed 仍為 Replace。錯誤 YAML 結構、重複策略組、節點與組名稱衝突會阻止生成；Replace 的 rules 若仍指向刪除的舊節點也會拒絕，Merge 保留的節點可繼續被引用。同名 Merge 必須先在來源或新輸入處理，不會自動覆蓋。未涉及部分的註解和引號盡量保留；這還不是完整 Mihomo validator。已有節點 Parse Preview 和 Full YAML Diff Preview；新輸入協議仍僅 VMess/VLESS/Trojan/Shadowsocks/Hysteria2，其他新協議尚未實作。

---

## 常見問題

### 瀏覽器打不開

```bash
systemctl status clash-yaml-manager
journalctl -u clash-yaml-manager -f
ss -tulnp | grep 8899
```

### 提示 `proxy not found`

說明策略組裡還有不存在的節點或策略組引用。工具會盡量自動清理，但遇到特殊 YAML 結構時，建議檢查產生後的 `proxy-groups`。

### 想修改預設 YAML

修改：

```text
/opt/clash-yaml-manager/defaults/default.yaml
```

然後重啟：

```bash
systemctl restart clash-yaml-manager
```

### 想修改頁面樣式

修改：

```text
/opt/clash-yaml-manager/templates/index.html
```

然後重啟：

```bash
systemctl restart clash-yaml-manager
```
