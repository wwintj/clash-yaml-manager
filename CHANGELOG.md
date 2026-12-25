# Changelog

## Unreleased

## v1.12.1 - 2026-12-26

### Changed

- 更新內建預設 YAML 模板（`defaults/default.yaml`）路由規則集，維持既有的動態國家分組架構（22 個功能策略組、`proxies: []`）與連接埠／DNS 設定不變：移除先前重複歸類在 `🌍 国外媒体` 下的 62 條 AI 規則；於 `💬 Ai平台` 補齊 `antigravity`、`grok.com`、`clau.de`、`geminiweb-pa.clients*.google.com`、`notebooklm-pa.googleapis.com` 等規則，並更新約 500 條海外、直連與廣告過濾規則；同時無損去除 175 條完全重複的規則行（保留首次命中順序，共 10,585 條規則）。既有安裝升級時仍依保留契約不覆寫既有 `defaults/default.yaml`。

## v1.12.0 - 2026-12-16

### Added

- 新增遠端整合管理選單腳本 `remote-manage.sh`（與 `remote-install.sh`、`remote-update.sh`、`remote-uninstall.sh` 同源產生，預設解析最新 Stable Release），透過單一入口提供一鍵安裝、一鍵升級、一鍵卸載、服務狀態與近期日誌、重新啟動服務及受管 HTTPS 狀態檢查，亦支援直接子命令（`install` / `update` / `uninstall` / `status` / `logs` / `restart` / `https`）。
- `install.sh` 與 `update.sh` 於服務就緒後自動在本機註冊快捷命令 `cym`（預設位於 `/usr/local/bin/cym`，方便透過 `sudo cym` 開啟管理選單）；`uninstall.sh` 於刪除專案目錄時會安全清理屬於本專案的 `cym` 捷徑。
- 「設定 → 總覽」新增唯讀「一鍵維運命令（SSH）」複製列，方便直接複製管理選單、一鍵升級與一鍵卸載命令（Web 介面維持低權限，不執行提權或系統指令）。

### Changed

- 全面精簡繁體中文 Web UI 並升級為更克制的現代深色視覺（柔和邊框、去巢狀卡片與清晰的按鈕主次）：登入後標頭整併為單列緊湊導覽；首頁「產生 YAML」首屏聚焦「貼上節點」與主操作按鈕，未產生前不再顯示空白狀態表，產生後直接於頂部高亮呈現臨時連結、複製與下載操作；YAML 來源／更新模式、輔助多節點、策略選項、策略引擎、國家偵測、草稿保留設定與底部說明均收進可折疊區塊，並即時顯示自訂摘要與自動展開驗證提示；固定訂閱與系統設定頁同步收緊排版與分隔線。

## v1.11.0 - 2026-12-15

### Added

- 新增遠端一鍵卸載腳本 `remote-uninstall.sh`（由 `scripts/remote_lifecycle.py` 與 `scripts/build_bootstraps.py` 與 `remote-install.sh`、`remote-update.sh` 同源產生），預設解析最新 Stable Release、透過 `/dev/tty` 進行確認提示，並持有所屬 Deployment Guard 避免與升級流程競爭；README 頂部亦集中展示一鍵安裝／升級／卸載三組命令。

### Deployment

- `install.sh` 與 `update.sh` 在預檢階段新增 Python ≥ 3.10 檢查與直譯器自動選擇（依序檢查 `CLASH_PYTHON`、`python3`、`python3.13`–`python3.10` 及 `/opt/python/*/bin/python3`）：在 Debian 11 等僅有 Python 3.9 的主機上會於建立備份或詢問密碼前提前停止並顯示清楚的處理步驟；若已提供或於 `/opt/python` 安裝 Python ≥ 3.10，升級會在備份舊 `venv` 後自動重建虛擬環境，並拒絕位於 `/root` 下無法供 `clashyaml` 服務帳戶存取的直譯器路徑。

## v1.10.1 - 2026-12-14

### Fixed

- 外部來源的 Raw／Base64 訂閱中，狀態行（例如 `STATUS=剩餘流量`）或不支援的協定（例如 `tuic://`、`ssr://`、`anytls://`）不再讓整份訂閱失敗；這些行會被略過並顯示略過數量，與 Clash YAML 來源一致。只有沒有任何支援節點時才視為錯誤；支援協定但格式錯誤的連結仍會讓來源失敗。
- 自動重新整理時，單一固定訂閱的本機狀態錯誤（例如快取檔遺失或權限不符）不再中斷整輪掃描並永久阻擋其他訂閱；該訂閱會記錄錯誤並進入退避，其他訂閱照常更新。若連錯誤紀錄都無法寫入，仍維持原本的安全失敗。
- 「變更管理密碼」視窗不再因點擊背景或按 Esc 而關閉，只能透過右上角 X、取消或提交關閉，避免輸入內容遺失。
- 自訂 YAML 中以錨點（`&base`／`*base`）共用 `proxies` 清單的策略組，產生時不再互相混入彼此的節點；每個策略組會各自處理。
- GeoIP 讀取改用共享鎖：自動重新整理、健康策略同步與 Diff Preview 同時讀取時不再互相排斥，避免以空的 GeoIP 結果產生並保存錯誤的國家分組。
- 完整代理健康檢查的每批時間預算改依探測逾時與節點數計算；選擇 15 秒逾時時，即使大部分節點逾時也會記錄結果，而不是整批回報「探測引擎無法完成」。整體 235 秒上限不變。
- 修正 VLESS／Trojan 分享連結查詢參數中的 `+` 被轉成空白字元的問題（例如 `path=/a+b`），與 Hysteria2 行為一致；VMess／VLESS 支援將 `splithttp` 對應為 `xhttp`，並明確拒絕 Mihomo 不支援的傳輸方式（如 `kcp`、`quic`），避免靜默改走純 TCP。
- 修正節點名稱國家偵測誤判：`CN2`（如 `CN2 GIA`）不再被判為中國，裸代碼 `AI`、`TG` 不再誤判為安圭拉或多哥而導致正常節點衝突歸類為未知（完整國名、國旗與手動 `AI|`／`TG|` 仍有效）。
- 固定訂閱編輯頁改以唯讀中繼資料檢查受管 Mihomo 狀態，不再於每次 GET 時雜湊並執行 `mihomo -v`；代理健康檢查遇到節點設定解析錯誤時改回報「無法使用」而非誤報引擎錯誤；刪除訂閱時若移除舊目錄失敗不再回傳 503 或跳過健康狀態清理。
- 修正介面遺漏的繁體中文顯示與 413 處理：產生 YAML 失敗重繪（HTTP 400）保留前端翻譯表；補齊 Hysteria2 與 GeoIP 過大錯誤的繁體中文提示；`/parse-nodes` 過大請求改回傳 JSON 413、固定訂閱過大請求留在原表單頁。

### Security

- 登入時的密碼雜湊不再於持有登入限速鎖與認證鎖期間執行，且所有 worker 同時最多只進行一次雜湊；並行的登入請求短暫等待後回應 429，避免大量登入請求佔滿 Gunicorn worker、拖慢固定訂閱連結。每個 IP 的嘗試次數上限維持不變。
- `/change-password` 驗證目前密碼改納入既有登入限速器，防止濫用已登入工作階段暴力猜測目前密碼。
- 外部來源抓取的 SSRF 位址過濾新增拒絕 NAT64 過渡前綴（`64:ff9b::/96` 與 `64:ff9b:1::/48`）。
- 將 Bootstrap 5.3.3 CSS／JS 完整內建於 `static/vendor/`，不再載入外部 jsDelivr CDN，並於 HTML 回應補上 `Content-Security-Policy`（`script-src 'self'`）、`X-Frame-Options: DENY` 與 `X-Content-Type-Options: nosniff`；同時移除未再使用的舊模板 `templates/index-backup.html` 與 `templates/index-cn.html`。

### Deployment

- `update.sh` 在共用部署函式（例如停止 timer、備份 state）內失敗時，現在也會顯示升級失敗、備份位置與回滾說明，並將 `mihomo-manifest.json` 納入升級備份；若重啟或健康檢查失敗，會還原本次寫入的 `INSTALLATION.json`，避免重跑 `remote-update.sh` 誤報「Already up to date」。
- `uninstall.sh` 在選擇保留資料時，一併備份自訂的 `defaults/default.yaml`。
- `mihomoctl.sh` 與 `httpsctl.sh` 建立共用目錄後顯式設定權限（`chmod`），避免嚴格 `umask`（如 `027`）導致服務帳戶或 Nginx 無法存取。
- `install.sh` 先詢問連接埠與密碼，再複製程式與安裝依賴；首次安裝在提示時中斷或依賴安裝失敗後，可直接重新執行 `install.sh`，不再被誤判為「已有安裝」而無法重試。
- 選用的升級 Sidecar（OPTIONAL／STRICT）現在接受每個實際安裝都有的 `state/.last_cleanup`、`state/cleanup.lock` 與新的 `state/login_hash.lock`，不再在 STRICT 模式下每次升級都失敗並使服務停止；單檔上限提高至 32 MiB，與 GeoIP 資料庫上限一致。
- 離線恢復工具（開發預覽）的 Package 驗證改為接受安裝程式實際寫入的 `.service-account` 格式（`clashyaml:<uid>:<gid>`），並與宣告的服務帳戶比對；相容性評估亦接受合法的 v1–v5 固定訂閱狀態檔與 v1 健康狀態檔。

## v1.10.0 - 2026-10-24

### Changed

- Web 介面全面改為繁體中文，不再提供英文介面：登入頁、主選單、產生 YAML、固定訂閱、設定、健康檢查與策略選項的標籤、按鈕、說明、狀態與錯誤提示都改為繁體中文；國家選單改顯示繁體中文國名（依 CLDR 產生，國家偵測規則不變）。Telegram 自動通知與測試通知也改為繁體中文。
- 產生的 YAML、策略組名稱、訂閱連結與 API 回應欄位維持不變；SSH 命令列工具（`httpsctl.sh`、`mihomoctl.sh`）與安裝／升級腳本的輸出暫不變更。

## v1.9.0 - 2026-10-17

### Added

- 新增三個離線恢復工具的**開發預覽**。它們隨程式碼提供，但沒有接入安裝、升級或 Web UI，須由操作者從獨立、可信的 checkout 手動執行，來源必須是另外準備、已停止寫入的離線副本：
- Managed Recovery Package（`managed-upgrade-v1`）：把離線副本中的程式與資料保存成私人 Package，寫入固定的 root 私人目錄，並可驗證內容未被改動。這不是完整的 VPS 快照，也不恢復 ACL／xattr／capabilities。
- 唯讀檢視：列出、驗證 Package 並查看狀態，可對合成的離線目標做恢復 Dry-run，並列出 ABI、依賴、State 相容性等尚未證明的恢復前提。
- 唯讀相容性評估：區分可信工具觀測、Package 已驗證資料、Release 證據與操作者／合成聲明，以具體拒絕碼排除明顯不相容的 Runtime／State；可完成的評估目前一律回報 `ASSESSMENT_BLOCKED`，`ASSESSMENT_SUPPORTED` 永遠為 false。
- 以上工具都不做 Restore Apply 或 Prune，不代表 production 已可恢復；更新備份 Sidecar 仍預設關閉，Legacy Backup 不變。

### Fixed

- 建立、驗證或檢查離線備份時（包括預設關閉的更新備份 sidecar），如果路徑上層的 `/tmp`、`/root` 這類共用目錄裡剛好有其他程式在新增或刪除無關的檔案，工具不會再誤報 `BACKUP_CHANGED` 而中止。路徑上的目錄若真的被換掉，或類型、擁有者、權限被改動，仍然會拒絕。
- VLESS／VMess 分享連結的傳輸方式改為對應 Mihomo 的寫法：H2（VLESS `type=http`、VMess `net=http`）輸出 `network: h2`；TCP + HTTP 偽裝（VLESS `headerType=http`、VMess `type=http`）輸出 `network: http` 與 `http-opts`；`httpupgrade` 輸出 `ws` 加 `v2ray-http-upgrade: true`；`xhttp` 帶出 `xhttp-opts`（`path`、`host`、`mode`）。過去 HTTP 偽裝與 HTTPUpgrade 節點會被 Mihomo 當成純 TCP、H2 節點被當成 HTTP 偽裝、XHTTP 節點缺少 path／host／mode，因而無法連線。VLESS 的 `allowInsecure=1`／`insecure=1`（TLS／Reality）會寫入 `skip-cert-verify: true`。

## v1.8.2 - 2026-10-17

### Fixed

- Trojan 分享連結接受常見客戶端匯出的 `fp`（→ `client-fingerprint`）、`alpn`、`allowInsecure`／`insecure`（`0`／`1` → `skip-cert-verify`）與 `headerType=none`；其他未知參數仍拒絕。
- 外部訂閱來源抓取在第一個已核准位址連線失敗時，會依序嘗試其他已核准位址；HTTPS 來源不再允許被重新導向降級為 HTTP。
- `state/temporary_links.json` 的 tombstone 最多保留 10,000 筆，狀態檔不再無限增長；ID 仍為 96-bit 隨機值。
- 移除 Generate 表單中未使用的 `single_*` 欄位處理。

### Deployment

- `requirements.txt` 為 Flask、Werkzeug、ruamel.yaml、gunicorn 加上主版本上限，避免安裝／升級時拉入未驗證的不相容大版本。
- 新增 `.github/workflows/ci.yml`：推送 main 與 Pull Request 時自動執行完整驗證（不發布）。
- 安裝完成時提示 HTTP 明文風險與 `httpsctl.sh`；安裝失敗時說明以 `uninstall.sh` 清理後重試。

## v1.8.1 - 2026-10-17

### Fixed

- VLESS 分享連結的 `flow`（例如 `xtls-rprx-vision`）會寫入節點，Reality + Vision 節點不再因缺少 flow 而無法連線。
- VMess／VLESS 的 gRPC 與 H2 傳輸會產生 `grpc-opts`（`grpc-service-name`）及 `h2-opts`（`host`、`path`），不再只輸出 `network` 而缺少必要選項。
- 備註含 `|` 的節點連結（例如 `#HK | 01`）在手動輸入與外部 Raw／Base64 來源中都能正確解析，不再誤報協議不支援或整個來源無效。

## v1.8.0 - 2026-10-10

### Added

- 可配置有限 `SESSION_LIFETIME_DAYS`（預設 30、合法 1–3650 天），Cookie／簽章有效期一致、活動滑動續期，Runtime 顯示生效值；登出、密碼及 Secret Key 撤銷保持，瀏覽器可能縮短 Cookie 保存時間。
- Upload／Generated Output／Web Overlay Backup 各自支援 `timed`／`keep`，舊預設與 hours／days fallback 保留；`TEMP_LINK_LIFETIME_HOURS` 可獨立設定有限 `/t/` 授權，不改既有到期、撤銷、tombstone 或 Fixed lifecycle。
- Generate 草稿新增明確本機 `Keep draft until I clear it`，預設仍 30 天；Clear 不會被待執行 autosave 復活，僅保存 allowlist 欄位，明列節點 URL 的共享瀏覽器隱私與儲存失敗限制。
- 新增唯讀 Backup Audit、Manifest v1 Verifier、Offline Snapshot Writer、固定 allowlist 的 Collector 與私人 Trust Anchor Catalog；以有界 no-follow IO、來源 ownership／role、canonical digest、no-replace 發布及身份清理驗證明確離線範圍。`FULL_TREE` 僅表示輸入 representation，所有工具固定 `restore_proven=false`。

### Changed

- 已認證表單與 Parse／Diff AJAX 在明確操作前取得 same-origin、no-store fresh CSRF token；保留有限驗證與草稿，不背景 polling、重新認證或重送拒絕的 POST。
- Web timed cleanup 僅有界掃描固定目錄的安全普通 YAML，核對 no-follow／filesystem／inode／owner／hardlink；keep 不掃描，未知或不安全物件保留，不清理 state、Fixed cache 或 protected backups。

### Deployment

- 新版 direct／remote updater 共用 root 私人 Deployment Guard 與已驗證 FD，保護至 remote 最終 metadata；衝突返回 75，不可由普通環境字串跳過。歷史 updater、install/uninstall 與外部 writer 不自動受保護。
- 新增明確 opt-in verified Sidecar，**預設 OFF**；OPTIONAL／STRICT 需精確外部 writers quiet 聲明及真正 systemd/cgroup、ownership、來源與磁碟 gates。僅在 legacy state backup 後、auth migration 前串接 Collector → Writer → Verifier → Catalog；**Legacy Backup、venv 與人工 rollback 材料保留**。全域安全／未知 IO／ENOSPC 失敗阻擋；不確定發布保留，不自動 restore 或刪備份。僅合成驗收，production、完整 VPS consistency、Restore 尚未證明；歷史 macOS Verifier 拒絕碼差異仍為 `ROOT_CAUSE_UNKNOWN`。

### Fixed

- Sidecar 無效 mode、明確空字串／大小寫／空白變體或缺少精確 YES，在共同 guard 入場後、任何部署副作用前拒絕；Direct 與 remote no-op／歷史 child 同步檢查，保留原 75／78、channel／SHA／FD 與後段 quiet gate。
- `POST /process` 直接回傳 HTTP 400 驗證錯誤時，Generate YAML 導覽保持 `aria-current="page"`；其他導覽、驗證、redirect 與狀態碼不變。

## v1.7.0 - 2026-10-08

### Changed

- Simplify the login screen into a compact password-only sign-in experience with password-manager support, without changing authentication behavior or the authenticated interface.
- Simplify the authenticated application header by integrating the main navigation and removing static dashboard metadata, while preserving routes and account actions.
- Simplify authenticated success and error feedback by removing dashboard-style headings while preserving message semantics and accessibility.

## v1.6.0 - 2026-10-07

### Changed

- Simplify the built-in YAML template with dynamic country groups and place real nodes first in the Default primary selector, followed by only the country groups actually present.

### Fixed

- Update README and current Fixed Subscriptions documentation to reflect the v1.5.0 Stable management experience, and require README narrative review during feature completion and release audits.

## v1.5.0 - 2026-10-07

### Changed

- Improve Fixed Subscriptions management with search, status filtering, sorting, compact source/health summaries, and clearer responsive actions.

## v1.4.1 - 2026-10-04

### Fixed

- Correct post-v1.4.0 documentation that still described Hysteria2 as main-only or unreleased.

## v1.4.0 - 2026-10-04

### Added

- Add Hysteria2 / HY2 inputs to Generate, Fixed Subscriptions and External Raw/Base64/Clash sources, with strict pinned-Mihomo fields and credential-safe previews.

## v1.3.2 - 2026-10-04

### Fixed

- Prevent Linux access-time updates from falsely failing the unsafe-auth-object release audit; object identity, structure and symlink targets remain checked.

### Deployment

- Add manual Ubuntu release-candidate validation before stable publication, using the same full checks through a validation-only command.

## v1.3.1 - 2026-10-03

### Changed

- Unify Web UI labels, help and validation messages in English.
- Share typography, controls and responsive layouts across Login, Generate, Fixed Subscriptions and Settings.
- Make navigation, tabs, buttons and forms more compact, with clearer action hierarchy and less panel whitespace.

### Fixed

- Improve button text alignment, keyboard focus, form labels and table/code scrolling on narrow screens.
- Correct Endpoint automatic interval visibility and prevent action buttons from stretching.

## v1.3.0 - 2026-10-02

### Added
- Preview complete YAML changes before generating, using current inputs and the same output pipeline; private previews do not save files or subscription links.
- Add optional Generate Merge mode to preserve source nodes and append submitted nodes, with explicit name-conflict errors and saved draft mode; Replace remains the default and Fixed remains Replace only.
- Accept Trojan TCP/WebSocket and Shadowsocks inputs in Batch, Auxiliary, Parse, Fixed and External Raw/Base64/Clash sources, including automatic refresh. Preserve passwords; reject unsupported transports, plugins and URI options.

### Changed
- Align current feature manuals and README with the v1.3 release scope while retaining historical acceptance reports.

### Fixed
- Keep long generated filenames within the mobile layout without changing download behavior.
- Use a protocol-neutral message when an external import has no supported nodes.

### Security
- Hide Trojan/Shadowsocks credentials in ordinary previews and Health observations, and keep private YAML values out of parser warning output during Generate, Fixed imports, Diff and Health.

## v1.2.1 - 2026-10-01

### Fixed
- Make the Settings runtime build-identity regression derive its expected development label from the current VERSION, so release validation remains version-agnostic after a minor-version bump.

## v1.2.0 - 2026-09-30

### Added
- Add persistent Fixed Subscriptions with custom/default base YAML, stable bearer URLs, source editing and explicit enable, disable, regenerate and delete controls.
- Merge ordered Manual, Remote URL and Uploaded sources; import VMess/VLESS from Clash YAML, raw and Base64 lists with last-good cache and manual refresh.
- Add Off-by-default automatic source refresh with seven intervals, bounded history, failure backoff and an independent systemd worker.
- Add independent Off/Manual/Automatic Endpoint TCP and Full Proxy HTTPS observations, failure thresholds, per-subscription settings and a bounded health scheduler.
- Add optional SSH-managed Mihomo v1.19.31 for Linux amd64/arm64; select verified amd64 v1/v2/v3 artifacts from CPU capabilities with execution-only fallback.
- Add Country and selected Special group policies: Preserve (default), Select, URL-Test, Fallback and round-robin Load-Balance.
- Add Off-by-default Health-aware Policy for fresh confirmed Proxy Unhealthy candidates, with per-group minimums and fail-open behavior.
- Add Off-by-default offline GeoIP Country Assist with administrator-supplied MMDB, public literal IP lookup and Manual/Name priority.
- Add modular authenticated Settings for Overview, GeoIP, global Health defaults, read-only Runtime and Notifications.
- Add an optional SSH/root Nginx HTTPS assistant with Certbot Webroot, private transactions, ownership/drift checks, disable and rollback.
- Add Off-by-default Telegram alerts for automatic incident/recovery transitions, with masked private credentials and explicit test/removal actions.

### Changed
- Read supported Fixed v1–v5 as v6 defaults in memory and Health v1 as v2 without read-time schema promotion, URL rotation or automatic opt-in.
- Preserve Fixed policies, country mode, caches and top-level nodes across refresh and health reconciliation; keep name-independent health identities and discard stale results.
- Reconcile enabled policies after committed Proxy observations and bounded periodic scans; unchanged YAML does not create a revision.
- Centralize global Proxy defaults in Settings while retaining the Fixed compatibility route and per-subscription overrides.
- Align current manuals, backup/rollback guidance and release validation documentation with the integrated feature set; retain historical acceptance evidence.

### Fixed
- Reject FIFO, directory and symlink JSON state before reading so corrupt local objects cannot block authentication, temporary access or update preflight; fail closed on broken login-limiter state links without rewriting them.

### Security
- Commit Fixed revisions/cache/config through a private atomic registry pointer; use 128-bit bearers, permanent token-hash tombstones, constant-time authorization and Fixed access-log redaction.
- Validate source URLs, every DNS answer and redirect, pin numeric public addresses, verify TLS and bound time/body sizes without environment proxies; keep provider/node secrets out of operational errors and history.
- Keep network/probe work outside authoritative locks, reject optimistic conflicts and bound Endpoint/Proxy jobs with private temporary configs, secret-protected loopback controllers and process cleanup.
- Restrict managed automatic groups to their generated nodes; optional health filtering preserves top-level/manual nodes and fails open when observations or candidates are insufficient.
- Redact temporary, legacy and signed subscription request logs alongside Fixed bearers; disable inherited access logs in newly generated managed Nginx server blocks. Existing integrations retain their configuration until reviewed over SSH.
- Keep Settings GET local-only, GeoIP offline and notification state strictly private; sanitize alerts, bound direct verified Telegram delivery and isolate delivery failures/configuration races without a queue or retries.

### Deployment
- Preserve independent state, managed Mihomo artifacts, operator defaults and HTTPS configuration through ordinary updates; absent optional features remain Off, with no automatic Mihomo/GeoIP/Telegram/Certbot work.
- Manage separate source and health unit pairs, stop writers before state backup and recover previous health units/timer flags on setup failure.
- Validate public/loopback APP_BIND_HOST, retain direct HTTP defaults and detach only verified project Nginx integration on uninstall while preserving certificates and unrelated users/files.

## v1.1.1 - 2026-09-28

### Deployment
- Make the 30-second deployment readiness timeout explicit so release validation passes across ShellCheck versions without changing runtime behavior.

## v1.1.0 - 2026-09-28

### Added
- Add explicit `--channel main` installation/update for test VPS deployments, pin downloads to resolved commit SHAs, and keep stable as the default without fallback.
- Record atomic installation metadata and show development build identity; compare main SHAs and protect returns to same/older Stable releases.
- Save browser-local generation drafts for 30 days, including auxiliary rows, policies, source choice and manual corrections; restore after refresh/login and provide confirmed Clear Draft.
- Parse mixed COUNTRY|NAME|URI, NAME|URI and URI input with editable preview and latest-input parsing on Generate.
- Share a complete 249-region ISO catalog across detection and searchable selectors; allow Unknown warnings in a dynamic other-nodes group.
- Issue 16-character random temporary links with atomic shared metadata, independent expiry and permanent ID tombstones.

### Changed
- Extend sessions to 30 days with sliding renewal while preserving CSRF and global password-change invalidation.
- Default uploads to one hour, outputs to 24 hours and cleanup to hourly; keep backups separate and legacy day-based settings compatible.
- Display generation expiry and responsive node previews while retaining legacy subscription routes.

### Fixed
- Keep Parse Preview columns stable with wrapped warnings, normal-height action buttons and desktop/tablet/mobile layouts.
- Prevent country-search and auxiliary-input Enter keys from implicitly generating YAML; only the identified Generate submitter may proceed.
- Recover rejected CSRF forms through a fresh GET and a one-time notice, preserving browser drafts and the finite token lifetime; return a recoverable JSON error for node parsing.
- Preserve input through failed submissions and require reselecting Custom YAML after refresh; never save uploaded file contents in drafts.
- Submit auxiliary nodes separately so repeated generation does not append duplicate rows to Batch Nodes.

### Deployment
- Disable Gunicorn's unused control socket for the nologin service account; require Gunicorn ≥25.1.0 and its Python ≥3.10 runtime.
- Share install/update readiness checks with a 30-second budget, one-second retry interval and public `/healthz`; require HTTP 200 and systemd active before reporting completion. On failure, return nonzero, show service diagnostics and retain upgrade backups with manual rollback guidance.

## v1.0.2 - 2026-09-26

### Deployment
- Validate the authoritative remote annotated tag object when GitHub Actions checkout flattens its local tag reference to a commit; still reject genuinely lightweight remote tags.
- Preserve existing tags and Releases during verification, with regression coverage for the observed runner checkout behavior.

## v1.0.1 - 2026-09-26

### Added
- Establish a 178-test Phase 1/2 regression baseline and extend it with release, lifecycle and non-empty password coverage.
- Add a single VERSION source, a small Web version footer, and a release orchestrator that validates, updates metadata, creates annotated tags, pushes and verifies GitHub Releases.
- Add tag-triggered GitHub Actions release validation using the built-in GITHUB_TOKEN.

### Fixed
- Reject malformed YAML structures, duplicate groups and dangling rule targets; preserve surviving comments and singly encoded VLESS paths, validate ports and atomically publish concurrent YAML outputs.
- Keep administrator password input unchanged, including leading/trailing spaces; reject only truly empty new passwords and mismatched confirmation.
- Remove the public contact email from current documentation and prevent its return in README.

### Security
- Protect forms with CSRF, use POST-only logout, bound session lifetime, and make proxy-header trust opt-in.
- Replace reversible password storage with shared Werkzeug hashes, atomic credential migration, immediate multi-worker password consistency and global session invalidation after password changes.
- Add cross-worker IP login limits with HTTP 429, Retry-After, expiry and pruning.
- Run the service as a dedicated clashyaml account with root-owned read-only application code and private runtime directories.
- Use unique 128-bit output identities and V2 subscription HMACs; retain legacy-file links without allowing weak tokens to authorize new files.

### Deployment
- Preserve deployed configuration, default YAML and runtime/auth state during upgrades; add preflight, backups, health checks and rollback guidance.
- Install and update exact published stable tags through standalone remote entrypoints, with version pinning, no-op updates and explicit downgrade opt-in; never fall back to main.
- Validate downloaded archive paths and VERSION before running scripts; retain the installed version's one-command uninstaller and safe account/data handling.
- Automate bounded README metadata and dated CHANGELOG updates; keep stable releases immutable and verify publication after pushing.

## v1.0.0 - Default YAML and Update Flow

Initial public release focused on one-command VPS deployment and Clash/Mihomo YAML node replacement.

### Added

- Web panel for uploading an existing Clash/Mihomo YAML and generating a cleaned replacement.
- Default YAML fallback at `defaults/default.yaml`, so a config can be generated without uploading a YAML file.
- Cleaned built-in default YAML with the expired `vmess` node removed.
- Batch node input using `国家代码|节点名称|节点链接`.
- `vmess://` and `vless://` parsing.
- Automatic country flag prefixing and country/region proxy group insertion.
- Optional special proxy groups for Netflix, YouTube, AI platforms, and Telegram.
- Change-password flow in the Web panel.
- Password storage via `APP_PASSWORD_B64`, allowing spaces, symbols, and non-ASCII characters.
- `install.sh` for one-command install.
- `update.sh` for upgrading code while preserving deployed configuration and runtime data.
- `uninstall.sh` for service cleanup and optional data backup.
- Compact `/s/...` YAML subscription links for Clash/Mihomo clients, while keeping older signed links compatible.
- Progress feedback when deleting temporary upload and output files.
- Built-in SVG favicon for the browser tab.

### Changed

- YAML upload is now optional; when omitted, the app uses `defaults/default.yaml`.
- README now puts one-command install, update, and uninstall first.
- Gunicorn systemd target fixed to `app:app`.

### Validation

- Python syntax check passed for `app.py`, `core/parser.py`, and `core/yaml_utils.py`.
- Default YAML was checked to ensure stale `redmi` / `vmess` references were removed.
