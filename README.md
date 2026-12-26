# 武吉加里尔活动时间表

给出租车司机看的活动时间表，追踪两个场地：

- **TM National Stadium**（武吉加里尔国家体育场，旧名 National Stadium Bukit Jalil）
- **Unifi Arena**（武吉加里尔室内体育馆，旧名 Axiata Arena）

每场活动显示：日期、场地、开场时间、**预计散场时间（红色大字）**、建议载客时段、大约人数、导航按钮。

## 运作方式

```
GitHub Actions（自动跑，免费）
  每星期一、四 早上 7:00  搜索未来 180 天活动
     │
     ├─ Claude API + 网络搜索 → 找活动，按固定 JSON 格式回复
     ├─ Python 核对：打开来源网页，确认网页里真的有这个场地和日期
     ├─ 合并：同场地、同日期、名字相似 = 同一场（更新而不重复）
     ├─ 估算散场时间与载客时段（config/settings.json 可调）
     └─ 更新 data/events.json → 发布到 GitHub Pages
```

如果搜索失败，网站会继续显示上一次的资料，不会变空。

## 文件说明

| 文件 | 用途 |
|---|---|
| `index.html` `css/` `js/app.js` | 网页（无框架） |
| `data/events.json` | 活动资料（程序自动更新） |
| `data/venues.json` | 场地、别名、人数、导航链接 |
| `data/meta.json` | 最后更新时间 |
| `data/update_log.json` | 每次更新的记录（找到/拒绝/改动） |
| `config/settings.json` | AI 模型、搜索次数、散场时长假设 |
| `scripts/fetch_events.py` | 主程序：搜索 → 核对 → 合并 → 发布 |
| `scripts/validate_events.py` | 资料检查与来源核对 |
| `scripts/merge_events.py` | 去重与更新 |
| `scripts/estimate_end_time.py` | 散场时间估算 |
| `scripts/make_demo.py` | 生成示范资料 |
| `scripts/make_icons.py` | 生成 App 图标 |
| `tests/` | 测试 |

## 1. 在电脑上先看看（不需要 API key）

```powershell
cd C:\Users\user\Desktop\concertEvent
python scripts/make_demo.py      # 重新生成示范资料（日期以今天为准）
python -m http.server 8000
```

打开浏览器进入 http://localhost:8000 。网页上方会写明“示范资料”。

跑测试：

```powershell
python -m unittest discover -s tests
node tests/test_app.js
```

## 2. 上传到 GitHub

1. 在 GitHub 新建一个 **Public** 仓库（免费账号的 GitHub Pages 只支持公开仓库），例如 `bukit-jalil-events`。不要勾选 “Add a README”。
2. 在这个文件夹里执行：

```powershell
git init -b main
git add .
git commit -m "First version"
git remote add origin https://github.com/你的用户名/bukit-jalil-events.git
git push -u origin main
```

## 3. 开启 GitHub Pages

仓库 → **Settings** → **Pages** → Source 选 **GitHub Actions**。

然后到 **Actions** 页面，点 “Update events and deploy” → **Run workflow**。跑完后网址会是：

`https://你的用户名.github.io/bukit-jalil-events/`

## 4. 设定 Claude API key（开始自动更新）

1. 到 https://platform.claude.com 注册或登入，在 **Billing** 充值，再到 **API Keys** 建一个 key。
2. GitHub 仓库 → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**
   - Name：`ANTHROPIC_API_KEY`
   - Secret：贴上你的 key
3. 到 **Actions** → “Update events and deploy” → **Run workflow**（mode 选 `discover`）手动跑第一次。
4. 跑完后打开网站，示范资料会消失，换成真实活动。点进 Actions 的记录可以看到找到/拒绝了哪些活动。

API key 只存在 GitHub Secrets 里，不会出现在网页或程序码中。不要把 key 写进任何文件。

（想在自己电脑上测试真实搜索：PowerShell 执行 `$env:ANTHROPIC_API_KEY="你的key"; python scripts/fetch_events.py --dry-run`，只会显示结果，不会改文件。）

## 5. 加到爸爸手机桌面

用手机打开网站后：

- **安卓（Chrome）**：右上角 ⋮ → “添加到主屏幕” → “添加”
- **iPhone（Safari）**：下方分享按钮 ⬆️ → “添加到主屏幕” → “添加”

之后桌面上会有一个图标，像 App 一样打开。没有网络时也能看到上次的资料，网页会提示“没有网络”。

## 费用

- GitHub Pages + Actions：免费
- Claude API：模型用最便宜的 `claude-haiku-5-5`，每星期搜 2 次，每次最多 10 次网络搜索。
  粗估每次约 USD 0.10–0.20，**每月约 USD 1–2（约 RM 5–9）**。跑几次后到 Console 的 Usage 页面看实际花费。
- 建议在 Console 设定每月消费上限（例如 USD 5）。
- 想要资料更准，可以在 `config/settings.json` 把 `model` 改成 `claude-sonnet-5-6`，但会贵大约 10 倍。

## 限制

- **资料不一定齐全**：AI 搜索可能漏掉很迟才公布的活动，所以网页写的是“暂无已知活动”，不会写“没有活动”。
- **散场时间是估算**：除非官方公布散场时间，否则是“开场时间 + 活动类型的一般时长”。可在 `config/settings.json` 调整。
- **人数**：主办方很少公布人数，所以一般按场地容量显示（国家体育场约 5–8 万，室内体育馆约 1–1.6 万）。
- **来源核对**：有些售票网站挡程序或要用 JavaScript 才显示内容，这种情况必须有 2 个不同网站都报同一场活动，才会被接受。
- **更新频率**：每星期只搜 2 次，所以临时改时间或取消，网页可能要等到下次搜索才更新。需要时可以到 Actions 手动按 Run workflow。
- **GitHub 定时任务**：可能延迟几分钟到一小时才跑。公开仓库 60 天没有任何活动会被暂停定时任务；本项目每次更新都会提交资料，所以一般不会被暂停。如果收到 GitHub 的暂停通知，到 Actions 页面重新启用即可。
- 搜索失败时 GitHub 会发电邮通知你，网站继续显示旧资料。

## 调整

- 散场时长：`config/settings.json` → `durations_minutes`
- 载客时段：`pickup_window`（默认散场前 30 分钟到散场后 30 分钟）
- 加新场地：在 `data/venues.json` 加一项，并在 `scripts/fetch_events.py` 的 `venue_id` enum 和提示文字里加上。
