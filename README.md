# IDC 比价采集工具开发计划

> 本文按用户提供的对话重新收敛：项目不是全功能管理平台，也不是自动生成爬虫模板的 AI 系统，而是一款 **导入模板与账号数据后即可执行采集、标准化、筛选和比价的 WebUI 工具**。模板来源由用户自行通过 HAR / DOM / HTML / JSON 交给 AI 或人工处理；程序只负责把模板跑稳、把数据标准化、把结果展示清楚。


## 0. 当前首版实现说明

本仓库当前先采用 **Python 标准库实现**，不引入 Docker，也不强制第三方依赖。原因是第一版需要快速验证模板导入、HTML/JSON 解析、字段标准化和本地 fixture 测试，后续如果某些模块需要更高性能或更强安全隔离，再按需要引入 Go/Rust 子模块。

当前已提供的可运行能力：

```text
idc_compare/
  simple_yaml.py     # 轻量 YAML/JSON 模板加载
  template.py        # 模板结构与安全校验
  html_query.py      # 小型 HTML DOM 与 CSS 子集选择器
  parser.py          # HTML/JSON 字段解析
  normalizer.py      # IDC 产品字段标准化
  runtime.py         # fixture/HTTP 采集运行时
  probes.py          # 可选 TCP 连通性检测基础函数
  cli.py             # validate / fixture / crawl 命令
```

本地验证示例：

```bash
python -m idc_compare.cli validate templates/examples/generic_card_fixed.yaml
python -m idc_compare.cli fixture templates/examples/generic_card_fixed.yaml --list-html tests/fixtures/list.html
python -m unittest discover -s tests -v
```

当前没有具体 IDC 网站作为参考，因此首版重点是把“模板驱动运行链路”先写出来：后续拿到真实站点页面后，优先改模板、解析规则和 normalizer，而不是推翻整体结构。

## 1. 项目一句话定位

面向国内中小 IDC 售卖站的固定套餐产品，提供：

```text
模板导入与校验 → 账号/Cookie/Header 导入 → HTTP 采集 → HTML/JSON 解析 → 产品规格标准化 → 快照保存 → WebUI 筛选比价
```

程序只做“情报工具”：把各站点在售产品、规格、价格、库存、来源快照整理出来，帮助用户筛选和比较；不判断主机真实质量，不替用户做购买决策。只要模板提供字段或检测入口，程序就应尽量完成对应的数据爬取、清洗、标准化、快照留存和 UI 展示。

## 2. 必须坚持的项目边界

### 2.1 程序负责什么

1. 导入站点配置。
2. 导入账号、Cookie、Header、User-Agent 等请求资料。
3. 导入用户外部生成好的采集模板。
4. 校验模板格式、安全边界和可执行性。
5. 使用模板发起只读 HTTP 请求。
6. 按模板解析 HTML 或 JSON。
7. 将 raw_fields 标准化为统一产品报价对象。
8. 保存每次采集快照、价格、库存和原始来源。
9. 在 WebUI 中提供筛选、排序、比价、历史、来源查看。

### 2.2 程序不负责什么

1. 不自动生成未知网站模板。
2. 不自动理解未知网站业务逻辑。
3. 不绕过验证码、短信验证、二次验证、WAF 或风控。
4. 不做浏览器自动化优先方案；首版以 HTTP 请求为主。
5. 不把大厂云复杂计价、可配置套餐矩阵或购物车动态组合当作首版目标；但如果模板已经提供固定字段或接口，程序应按统一字段模型接收和展示。
6. 不自动下单、支付、续费、升级、取消服务、提交工单。
7. 不采集账单、余额、实名、发票、用户资料、工单等无关数据。
8. 不输出“推荐购买”“最佳选择”等主观结论。

## 3. 核心开发对象

本项目核心不是“爬虫脚本”，而是 6 个可组合的对象：

| 对象 | 作用 | 首版重点 |
| --- | --- | --- |
| Provider | 一个 IDC 站点 | base_url、provider_key、启用状态 |
| AccountProfile | 请求身份 | no_auth、cookie_auth、headers、cookies |
| Template | 外部导入的采集模板 | 请求、解析、标准化补充、安全限制 |
| RawProduct | 模板解析出的原始产品字段 | name、summary、price_text、stock_text、detail_url |
| NormalizedOffer | UI 比价使用的标准化报价 | 地区/机房、线路、CPU/频率、内存、存储、上/下行带宽、流量、防御、装机系统、优惠码、库存、价格、平台代理价、来源 |
| ProbeResult | 可选检测结果 | 测试 IP、测速、IP 质量、基础防火墙/端口连通性 |

## 4. 用户实际操作流程

```text
1. 用户在外部抓取目标站 HAR / DOM / HTML / JSON
2. 用户把这些材料交给 AI 或人工分析
3. 用户得到符合本项目规范的 YAML 模板
4. 用户在 WebUI 导入模板
5. 用户导入站点账号或 Cookie/Header
6. 用户绑定 Provider + AccountProfile + Template
7. 用户点击“测试模板”
8. 程序展示解析出的 raw_fields 和 normalized_offer
9. 用户确认后点击“执行采集”
10. 程序写入产品、价格、库存、快照
11. 用户在商品库和比价页筛选、排序、查看来源
```

这个流程是首版最重要的闭环，所有开发阶段都应围绕它展开。

## 5. 模板规范：这是项目最核心的部分

模板必须能被外部 AI/人工稳定生成，也必须能被程序稳定校验和执行。建议首版只支持 **单文件 YAML 模板**，后续再支持模板包。

### 5.1 单文件模板结构

```yaml
id: example_idc_vps_fixed
name: ExampleIDC VPS 固定套餐模板
version: 1.0.0
type: html          # html | api | mixed
provider_key: example_idc
base_url: "https://www.example.com"

safety:
  readonly: true
  allowed_methods: ["GET", "HEAD"]
  blocked_url_keywords:
    - pay
    - payment
    - checkout
    - submit
    - createOrder
    - addorder
    - renew
    - upgrade
    - cancel
    - terminate
    - ticket
    - invoice
    - profile
    - balance

request:
  entrypoints:
    - name: vps
      url: "/vps"
      method: GET
      response_type: html
  detail:
    enabled: true
    url_from_field: detail_url
    method: GET
    response_type: html

parser:
  list:
    type: html
    product_container: ".product-card"
    fields:
      external_id:
        type: attr
        selector: "a[href]"
        attr: href
        regex: "id=(\\d+)"
      name:
        type: text
        selector: ".title, h2, h3"
        required: true
      summary:
        type: text_list
        selector: ".spec li, .config li, .desc"
        join: " / "
      price_text:
        type: text
        selector: ".price, .money, .amount"
        required: true
      stock_text:
        type: text
        selector: ".stock, .status, button, a.btn"
      detail_url:
        type: attr
        selector: "a[href]"
        attr: href
        absolutize: true

  detail:
    type: html
    fields:
      full_spec_text:
        type: text_list
        selector: ".spec li, .config li, table tr, .product-detail"
        join: " / "
      detail_price_text:
        type: text_list
        selector: ".price, .cycle-price, .pricing li"
        join: " / "
      detail_text:
        type: text
        selector: ".content, .detail, body"

normalizer:
  source_fields:
    - name
    - summary
    - full_spec_text
    - detail_price_text
    - detail_text
  hints:
    category: vps
    default_currency: CNY
```

### 5.2 模板字段要求

模板必须尽量提供以下原始字段：

| 字段 | 必须 | 用途 |
| --- | --- | --- |
| name | 是 | 商品显示名、产品去重、辅助识别地区线路 |
| price_text | 是 | 价格解析入口 |
| summary 或 full_spec_text | 是 | 规格解析入口 |
| detail_url | 否 | 抓详情页补充规格和价格 |
| stock_text | 否 | 判断在售、缺货、售罄 |
| external_id | 否 | 产品去重，缺失时用 URL + 名称生成 |
| category | 否 | VPS、独服、虚拟主机、高防等分类 |

### 5.3 支持的解析类型

首版 parser 只做这些，避免复杂化：

| type | 输入 | 输出 | 示例 |
| --- | --- | --- | --- |
| text | CSS selector | 单段文本 | `.price` |
| text_list | CSS selector | 多段文本 join | `.spec li` |
| attr | CSS selector + attr | 属性值 | `a[href]` |
| html | CSS selector | innerHTML | `.detail` |
| json_path | JSON path | 单值 | `data.list` |
| concat_json_paths | 多个 JSON path | 拼接文本 | cpu + memory + disk |
| constant | 固定值 | 固定字段 | category=vps |
| regex | 来源字段 + 正则 | 提取值 | `id=(\d+)` |

首版不建议支持任意 Python/JS 脚本执行，脚本模板可以作为后期扩展，并且必须沙箱化。

### 5.4 模板字段对接规范

不同 IDC 站点模板字段名称肯定不一致，程序不能要求所有模板都用同一套页面字段名。模板需要通过 `mapping` 或字段名约定把站点字段接入标准字段。

```yaml
field_mapping:
  title: name
  package_desc: summary
  room: datacenter
  cpu: compute.cpu_cores
  cpu_freq: compute.cpu_frequency_ghz
  up: network.uplink_mbps
  down: network.downlink_mbps
  disk: storage.items
  os: os.available
  coupon: promotion.coupons
  stock: stock.raw_text
  agent_price: pricing.reseller_prices
  test_ip: probes.test_ips
```

对接原则：

1. 模板可以输出任意原始字段，但进入标准化前必须映射到标准路径或保留在 `extra_fields`。
2. 标准路径无法覆盖的内容，不丢弃，保存到 `raw_fields` 与 `extra_fields`。
3. 同一字段可来自列表页、详情页、API、优惠码接口、库存接口或检测配置接口。
4. 字段类型不一致时，由 normalizer 做类型转换；转换失败时保留原值并记录 warning。

### 5.5 核心可选字段清单

只要模板提供，程序就要处理并展示；没有提供则显示 unknown/null，不强行猜测。

| 类别 | 标准字段 | 说明 |
| --- | --- | --- |
| 地域 | `location.region`、`location.country_or_area`、`location.city`、`location.datacenter` | 地区、国家/地区、城市、机房 |
| 线路 | `line.line_type`、`line.isp`、`line.china_optimized` | CN2、CMI、BGP、软银等 |
| 处理器 | `compute.cpu_cores`、`compute.cpu_model`、`compute.cpu_frequency_ghz` | 核数、型号、频率 |
| 内存 | `memory.memory_gb` | 统一 GB |
| 存储 | `storage.system_disk_gb`、`storage.data_disk_gb`、`storage.total_disk_gb`、`storage.disk_type`、`storage.items` | 系统盘、数据盘、SSD/NVMe/HDD、多盘列表 |
| 网络 | `network.bandwidth_mbps`、`network.uplink_mbps`、`network.downlink_mbps`、`network.traffic_gb`、`network.ip_count`、`network.ipv6_count` | 总带宽、上行、下行、流量、IPv4/IPv6 |
| 安全 | `security.defense_gbps`、`security.firewall_note` | 防御、基础防火墙说明 |
| 系统 | `os.available`、`os.default` | 可选装机系统与默认系统 |
| 价格 | `prices`、`pricing.reseller_prices`、`promotion.coupons` | 普通价格、平台代理价、优惠码 |
| 库存 | `stock_status`、`stock.quantity`、`stock.raw_text` | 在售、缺货、库存数量 |
| 溯源 | `source.provider_key`、`source.upstream_provider`、`source.reseller_level`、`source.template_id` | 供应商、上游、代理层级、模板来源 |
| 检测 | `probes.test_ips`、`probes.speedtest`、`probes.ip_quality`、`probes.firewall_connectivity` | 测试 IP、测速、IP 质量、端口连通性 |

### 5.6 API 模板示例

如果用户通过 HAR 发现商品来自接口，模板可写成 API 类型：

```yaml
id: example_idc_api_vps
name: ExampleIDC API VPS 模板
version: 1.0.0
type: api
provider_key: example_idc
base_url: "https://www.example.com"

safety:
  readonly: true
  allowed_methods: ["GET"]
  blocked_url_keywords: ["pay", "checkout", "createOrder", "invoice", "ticket"]

request:
  entrypoints:
    - name: vps
      url: "/api/goods/list"
      method: GET
      response_type: json
      query:
        category: vps
        page: "{page}"
        limit: 50
  pagination:
    type: page
    page_param: page
    start: 1
    stop_when_empty_path: "data.list"
  detail:
    enabled: true
    url: "/api/goods/detail"
    method: GET
    response_type: json
    query:
      id: "{raw.external_id}"

parser:
  list:
    type: json
    root_path: "data.list"
    fields:
      external_id:
        type: json_path
        path: id
        required: true
      name:
        type: json_path
        path: name
        required: true
      summary:
        type: json_path
        path: description
      price_text:
        type: json_path
        path: price
        required: true
      stock_text:
        type: json_path
        path: stock_status
  detail:
    type: json
    root_path: data
    fields:
      full_spec_text:
        type: concat_json_paths
        paths: [cpu, memory, disk, bandwidth, traffic, defense]
        join: " / "
      detail_price_text:
        type: json_path
        path: price_list
```

## 6. 账号与请求资料规范

首版账号不是复杂用户系统，只是请求资料容器。

### 6.1 no_auth

```yaml
account_id: example_public
provider_key: example_idc
auth_type: no_auth
enabled: true
request_profile:
  user_agent: "Mozilla/5.0"
  headers:
    Accept-Language: "zh-CN,zh;q=0.9"
```

### 6.2 cookie_auth

```yaml
account_id: example_cookie_user
provider_key: example_idc
auth_type: cookie_auth
enabled: true
request_profile:
  user_agent: "Mozilla/5.0"
  headers:
    Accept-Language: "zh-CN,zh;q=0.9"
  cookies:
    - name: PHPSESSID
      value: "xxxxx"
      domain: ".example.com"
      path: "/"
```

要求：

1. Cookie、Token、Authorization 等敏感字段必须加密存储。
2. WebUI 只脱敏显示敏感字段。
3. 导出账号时默认不导出敏感值。
4. 运行时只将账号资料注入到同 provider 的请求中。

### 6.3 form_auth 延后

首版可以不做自动表单登录。如果要做，只允许登录请求：

```yaml
auth:
  type: form
  login_request:
    method: POST
    url: "/login"
    form:
      username: "{account.username}"
      password: "{account.password}"
  success_check:
    url: "/clientarea"
    positive_keywords: ["退出", "用户中心", "我的产品"]
    negative_keywords: ["登录", "密码错误"]
```

除登录外，不允许任何写操作 POST。

## 7. 模板执行流程：运行时必须做细

模板运行时是项目的核心模块，建议命名为 `TemplateRuntime`。

```text
1. 读取 Provider
2. 读取 AccountProfile
3. 读取 Template
4. 校验 Template Schema
5. 校验 safety
6. 创建只读 HTTP Client
7. 注入账号 Header/Cookie
8. 请求 entrypoints
9. 保存列表页 raw artifact
10. 执行 list parser，得到 RawProduct[]
11. 对每个 RawProduct 判断是否需要 detail
12. 请求 detail_url 或 detail API
13. 保存详情页 raw artifact
14. 执行 detail parser
15. 合并 list/detail raw_fields
16. 执行 normalizer，生成 NormalizedOffer
17. 如果模板提供测试 IP/测试文件且用户启用检测，创建轻量 ProbeTask
18. upsert ProviderProduct
19. 写入 ProductSnapshot
20. 写入任务日志和统计
```

### 7.1 RawProduct 合并规则

详情页字段与列表页字段合并时：

1. `name`、`external_id`、`detail_url` 默认以列表页为准。
2. `stock_text` 如果详情页非空，可覆盖列表页。
3. `price_text` 和 `detail_price_text` 都保留，由价格解析器统一处理。
4. `summary` 和 `full_spec_text` 都保留，由规格解析器统一拼接。
5. 所有原始字段必须保存在 `raw_fields`，不能只保存标准化结果。

### 7.2 请求安全规则

运行时每次请求前必须检查：

1. method 是否在 `allowed_methods` 内。
2. URL 是否属于 provider 的 base_url 域名或模板明确允许域名。
3. URL 小写后是否包含 blocked keywords。
4. 是否试图访问 invoice、ticket、profile、balance 等无关路径。
5. 是否为非登录 POST。

不满足则拒绝请求，并记录 `REQUEST_BLOCKED_BY_SAFETY`。

## 8. 产品标准化：第二个核心模块

模板负责“拿字段”，标准化负责“理解字段”。不同模板输出的 raw_fields 可能不同，但最终必须进入统一的 `NormalizedOffer`。

### 8.1 RawProduct

```json
{
  "provider_key": "example_idc",
  "template_id": "example_idc_vps_fixed",
  "external_id": "123",
  "name": "香港 CN2 VPS",
  "summary": "2核 CPU / 4G 内存 / 50G SSD / 10M 带宽",
  "price_text": "¥39/月",
  "stock_text": "立即购买",
  "detail_url": "https://www.example.com/cart?id=123",
  "full_spec_text": "CPU: 2核 / 内存: 4G / 硬盘: 50G SSD / 上行10M / 下行30M",
  "detail_price_text": "月付 39 元 / 年付 399 元",
  "datacenter_text": "HK-1 机房",
  "cpu_frequency_text": "2.6GHz",
  "os_text": "CentOS / Debian / Ubuntu / Windows",
  "coupon_text": "NEW20 八折",
  "reseller_price_text": "代理价 35 元/月",
  "test_ip_text": "203.0.113.10"
}
```

### 8.2 NormalizedOffer

```json
{
  "product_key": "stable-product-key",
  "provider_key": "example_idc",
  "name": "香港 CN2 VPS",
  "category": "vps",
  "location": {
    "region": "香港",
    "country_or_area": "HK",
    "city": null,
    "datacenter": "HK-1"
  },
  "line": {
    "line_type": "CN2",
    "china_optimized": true
  },
  "compute": {
    "cpu_cores": 2,
    "cpu_model": null,
    "cpu_frequency_ghz": 2.6,
    "dedicated_cpu": null,
    "virtualization": null
  },
  "memory": {
    "memory_gb": 4
  },
  "storage": {
    "system_disk_gb": 50,
    "data_disk_gb": null,
    "total_disk_gb": 50,
    "disk_type": "SSD",
    "items": [
      {"role": "system", "size_gb": 50, "type": "SSD"}
    ]
  },
  "network": {
    "bandwidth_mbps": 10,
    "uplink_mbps": 10,
    "downlink_mbps": 30,
    "bandwidth_type": "unknown",
    "traffic_gb": null,
    "traffic_reset_cycle": null,
    "ip_count": 1,
    "ipv6_count": null
  },
  "security": {
    "defense_gbps": null,
    "defense_type": null,
    "firewall_note": null
  },
  "os": {
    "available": ["CentOS", "Debian", "Ubuntu", "Windows"],
    "default": "Debian"
  },
  "prices": [
    {
      "billing_cycle": "monthly",
      "months": 1,
      "amount": 39,
      "currency": "CNY",
      "effective_monthly_price": 39,
      "raw_text": "月付 39 元"
    },
    {
      "billing_cycle": "annually",
      "months": 12,
      "amount": 399,
      "currency": "CNY",
      "effective_monthly_price": 33.25,
      "raw_text": "年付 399 元"
    }
  ],
  "stock_status": "onsale",
  "stock": {
    "quantity": null,
    "raw_text": "立即购买"
  },
  "promotion": {
    "coupons": [
      {"code": "NEW20", "description": "八折", "discount_type": "percent", "discount_value": 20}
    ]
  },
  "pricing": {
    "reseller_prices": [
      {"level": "agent", "billing_cycle": "monthly", "amount": 35, "currency": "CNY"}
    ]
  },
  "probes": {
    "test_ips": ["203.0.113.10"],
    "speedtest": null,
    "ip_quality": null,
    "firewall_connectivity": null
  },
  "source": {
    "url": "https://www.example.com/cart?id=123",
    "provider_key": "example_idc",
    "upstream_provider": null,
    "reseller_level": null,
    "template_id": "example_idc_vps_fixed",
    "template_version": "1.0.0"
  }
}
```

### 8.3 规格解析规则

标准化器从 `name + summary + full_spec_text + detail_text` 拼接文本中解析字段。

| 标准字段 | 单位 | 常见文本 | 解析结果 |
| --- | --- | --- | --- |
| cpu_cores | 核 | `2核`、`2C`、`2 vCPU` | 2 |
| cpu_frequency_ghz | GHz | `2.6GHz`、`主频 3.0 G` | 2.6 |
| memory_gb | GB | `4G内存`、`4GB RAM` | 4 |
| system_disk_gb | GB | `50G SSD`、`系统盘 50GB` | 50 |
| data_disk_gb | GB | `数据盘 100G` | 100 |
| disk_type | 枚举 | `SSD`、`NVMe`、`HDD` | SSD |
| bandwidth_mbps | Mbps | `10M带宽`、`带宽 10Mbps` | 10 |
| uplink_mbps | Mbps | `上行 10M`、`上行带宽 20Mbps` | 10 |
| downlink_mbps | Mbps | `下行 30M`、`下行不限` | 30 或 null |
| traffic_gb | GB | `1T流量`、`1000GB/月` | 1024 或 1000 |
| ip_count | 个 | `1个IP`、`IPv4: 1` | 1 |
| defense_gbps | Gbps | `20G防御`、`DDoS 20Gbps` | 20 |
| os.available | 列表 | `CentOS/Debian/Ubuntu/Windows` | 系统列表 |
| stock.quantity | 个 | `库存 12`、`剩余 3 台` | 12 |

核心正则建议：

```yaml
spec_patterns:
  cpu_cores:
    - "(\\d+)\\s*(核|核心|vCPU|CPU)"
    - "(\\d+)C"
  cpu_frequency_ghz:
    - "(\\d+(?:\\.\\d+)?)\\s*(GHz|G)\\s*(主频|频率)?"
    - "主频[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(GHz|G)"
  memory_gb:
    - "(\\d+(?:\\.\\d+)?)\\s*(G|GB)\\s*(内存|RAM)"
    - "内存[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(G|GB)"
  system_disk_gb:
    - "(\\d+(?:\\.\\d+)?)\\s*(G|GB)\\s*(SSD|硬盘|系统盘)"
    - "硬盘[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(G|GB)"
  bandwidth_mbps:
    - "(\\d+(?:\\.\\d+)?)\\s*(M|Mbps)\\s*(带宽)"
    - "带宽[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(M|Mbps)"
  uplink_mbps:
    - "上行(?:带宽)?[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(M|Mbps)"
  downlink_mbps:
    - "下行(?:带宽)?[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(M|Mbps)"
  traffic_gb:
    - "流量[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(G|GB|T|TB)"
    - "(\\d+(?:\\.\\d+)?)\\s*(G|GB|T|TB)\\s*流量"
  ip_count:
    - "(\\d+)\\s*个?\\s*(IPv4|IP)"
    - "IP[:：]?\\s*(\\d+)"
  defense_gbps:
    - "(\\d+(?:\\.\\d+)?)\\s*(G|Gbps)\\s*(防御|防护|DDoS|DDOS)"
    - "防御[:：]?\\s*(\\d+(?:\\.\\d+)?)\\s*(G|Gbps)"
```

### 8.4 地区与线路标准化

地区和线路直接影响比价，必须单独处理。

```yaml
location_keywords:
  香港: ["香港", "HK", "Hong Kong"]
  美国: ["美国", "洛杉矶", "圣何塞", "US", "Los Angeles", "San Jose"]
  日本: ["日本", "东京", "大阪", "JP", "Tokyo", "Osaka"]
  新加坡: ["新加坡", "SG", "Singapore"]
  台湾: ["台湾", "台北", "TW", "Taiwan"]

line_keywords:
  CN2: ["CN2", "CN2 GIA", "GIA"]
  CMI: ["CMI", "移动优化", "移动直连"]
  AS9929: ["9929", "AS9929", "联通精品"]
  BGP: ["BGP", "多线"]
  SoftBank: ["软银", "SoftBank"]
  Cera: ["Cera", "CERA"]
  IPLC: ["IPLC", "专线"]
```

当无法识别时，不要乱猜，填 `unknown` 并保留原始文本。

### 8.5 价格标准化

价格必须支持一个商品多个周期：

```yaml
price_patterns:
  monthly:
    months: 1
    patterns:
      - "¥?\\s*(\\d+(?:\\.\\d+)?)\\s*/\\s*月"
      - "月付[:：]?\\s*¥?\\s*(\\d+(?:\\.\\d+)?)"
      - "(\\d+(?:\\.\\d+)?)\\s*元\\s*/\\s*月"
  quarterly:
    months: 3
    patterns:
      - "季付[:：]?\\s*¥?\\s*(\\d+(?:\\.\\d+)?)"
  semiannually:
    months: 6
    patterns:
      - "半年付[:：]?\\s*¥?\\s*(\\d+(?:\\.\\d+)?)"
  annually:
    months: 12
    patterns:
      - "年付[:：]?\\s*¥?\\s*(\\d+(?:\\.\\d+)?)"
      - "¥?\\s*(\\d+(?:\\.\\d+)?)\\s*/\\s*年"
```

折算月价：

```text
effective_monthly_price = amount / months
```

如果价格字段只有一个数字，没有周期：

1. 优先使用模板 `normalizer.hints.default_billing_cycle`。
2. 如果模板未指定，标记为 `billing_cycle=unknown`。
3. 不要默认当作月付，避免误导。

### 8.6 库存状态标准化

```yaml
stock_rules:
  onsale: ["立即购买", "购买", "开通", "有货", "库存", "订购"]
  sold_out: ["缺货", "售罄", "已售完", "补货中", "无货"]
  disabled: ["暂停销售", "不可购买", "维护中"]
  quantity_patterns:
    - "库存[:：]?\\s*(\\d+)"
    - "剩余[:：]?\\s*(\\d+)\\s*(台|个|件)?"
  unknown_when_empty: true
```

### 8.7 优惠码与平台代理价格处理

如果模板提供优惠码、折扣接口、代理价格或会员价格，程序要保存为结构化数据，但不主动尝试组合下单。

```json
{
  "promotion": {
    "coupons": [
      {"code": "NEW20", "description": "八折", "discount_type": "percent", "discount_value": 20, "raw_text": "优惠码 NEW20 八折"}
    ]
  },
  "pricing": {
    "reseller_prices": [
      {"level": "代理", "billing_cycle": "monthly", "amount": 35, "currency": "CNY", "raw_text": "代理价 35/月"}
    ]
  }
}
```

处理规则：

1. 普通展示价格、优惠后价格、代理价格分开保存。
2. 优惠码只记录模板提供的结果，不自动提交订单验证。
3. 多代理等级价格按 `level + billing_cycle` 存多条。
4. 比价页默认展示普通价格，可切换展示代理价或优惠后估算价。

### 8.8 供应商与平台代理溯源

供应商溯源不是复杂业务系统，但需要把“这个价格来自哪里”记录清楚。

```json
{
  "source": {
    "provider_key": "example_idc",
    "provider_name": "ExampleIDC",
    "upstream_provider": "某上游云/机房/代理商",
    "reseller_level": "代理",
    "source_url": "https://www.example.com/cart?id=123",
    "template_id": "example_idc_vps_fixed",
    "template_version": "1.0.0",
    "captured_at": "2026-06-08T12:00:00Z"
  }
}
```

处理规则：

1. 模板能提供上游、机房、代理层级时就结构化保存。
2. 模板不能提供时不要猜测，只保留 provider 和 source_url。
3. 同一产品疑似来自同一上游时，可在 UI 通过字段筛选，但不自动断言真实供应链。

### 8.9 测试 IP、测速、IP 质量与基础防火墙检测

如果模板提供测试 IP 或测试文件 URL，程序可做轻量检测；检测是辅助情报，不作为购买结论。

支持的检测项：

| 检测项 | 输入 | 输出 |
| --- | --- | --- |
| ping | test_ip | 延迟、丢包率 |
| tcp_connect | test_ip + ports | 端口连通性，例如 22/80/443 |
| http_download | test_file_url | 简单下载速度、状态码 |
| ip_quality | test_ip | ASN、归属地、是否机房/住宅、黑名单命中；可接第三方 API |
| firewall_connectivity | test_ip + ports | 基础防火墙端口可达性 |

结果结构：

```json
{
  "probes": {
    "test_ips": ["203.0.113.10"],
    "speedtest": {"method": "http_download", "mbps": 85.2, "tested_at": "2026-06-08T12:10:00Z"},
    "ip_quality": {"asn": "AS64500", "country": "HK", "risk": "unknown"},
    "firewall_connectivity": [
      {"host": "203.0.113.10", "port": 22, "open": true},
      {"host": "203.0.113.10", "port": 443, "open": true}
    ]
  }
}
```

约束：

1. 检测必须限速，避免对目标站造成压力。
2. 检测端口必须由模板或用户配置，不能大范围扫描。
3. 检测结果单独入库并标注检测时间。
4. 没有测试 IP 时不做检测。

## 9. 产品去重与快照

### 9.1 product_key

产品需要稳定去重。建议：

```text
product_key = sha256(provider_key + "|" + external_id + "|" + normalized_name + "|" + normalized_url)
```

如果没有 external_id：

```text
product_key = sha256(provider_key + "|" + normalized_name + "|" + normalized_url)
```

### 9.2 ProductSnapshot

每次采集都写快照，不覆盖历史。

```json
{
  "snapshot_id": "uuid",
  "product_key": "stable-product-key",
  "provider_key": "example_idc",
  "captured_at": "2026-06-08T12:00:00Z",
  "template_id": "example_idc_vps_fixed",
  "template_version": "1.0.0",
  "raw_fields": {},
  "normalized_offer": {},
  "raw_artifacts": {
    "list_html": "artifact://run-001/list.html",
    "detail_html": "artifact://run-001/product-123.html",
    "api_json": null
  },
  "parse_warnings": []
}
```

快照用于：

1. 查看历史价格。
2. 查看库存变化。
3. 追溯某个价格来自哪个页面和模板。
4. 模板规则升级后回放旧数据。

## 10. WebUI 页面规划：只做工具必要页面

### 10.1 站点页 Providers

字段：

- 站点名称。
- provider_key。
- base_url。
- 默认账号。
- 默认模板。
- 启用状态。

操作：

- 新增/编辑/禁用站点。
- 绑定账号。
- 绑定模板。
- 运行采集。
- 查看最近采集状态。

### 10.2 账号页 Accounts

功能：

- 导入 no_auth / cookie_auth 配置。
- 手工编辑 Header / Cookie。
- 敏感值脱敏展示。
- 测试请求身份是否可访问目标 URL。

### 10.3 模板页 Templates

功能：

- 导入 YAML 模板。
- 编辑 YAML。
- Schema 校验。
- safety 校验。
- 绑定站点。
- 查看模板版本。

### 10.4 模板测试页 Template Test

这是首版最关键的 UI 页面之一。

用户选择模板和 fixture 后，页面必须展示：

1. 请求入口是否有效。
2. list parser 解析出多少个 RawProduct。
3. 每个 RawProduct 的 name、summary、price_text、stock_text、detail_url。
4. detail parser 是否命中。
5. 标准化后的 NormalizedOffer。
6. 未识别字段和警告。
7. 原始 HTML/JSON 快照入口。

表格示例：

| 商品名 | 原始价格 | CPU | 内存 | 硬盘 | 带宽 | 地区 | 线路 | 月付 | 年付 | 库存 | 警告 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 香港 CN2 VPS | ¥39/月 | 2 | 4G | 50G | 10M | 香港 | CN2 | 39 | - | 在售 | - |

### 10.5 采集任务页 Crawl Runs

展示：

- run_id。
- provider。
- template。
- account。
- 状态。
- 请求数。
- 解析商品数。
- 成功/失败数量。
- 失败原因。
- 开始/结束时间。

### 10.6 商品库 Products

筛选：

- 供应商。
- 分类。
- 地区。
- 线路。
- CPU。
- 内存。
- 硬盘。
- 带宽。
- 流量。
- 防御。
- IP 数。
- 月付价格区间。
- 年付价格区间。
- 库存状态。
- 更新时间。

展示：

- 商品名。
- 供应商。
- 地区/线路。
- CPU/内存/硬盘/带宽/流量/防御/IP。
- 月付、季付、年付、折算月价、代理价、优惠码。
- 库存。
- 测试 IP、测速/IP 质量/连通性摘要。
- 更新时间。
- 来源链接。
- 查看原始字段。

### 10.7 检测页 Probes

当模板提供测试 IP 或测试文件时，WebUI 提供检测结果页：

- 按供应商、地区、线路、机房筛选测试 IP。
- 展示 ping 延迟、丢包、HTTP 下载速度、TCP 端口连通性。
- 展示 IP ASN、归属地、风险/黑名单摘要。
- 展示检测时间与检测失败原因。
- 明确提示检测结果仅为基础网络情报，不代表机器实际体验。

### 10.8 比价页 Compare

只做客观比较：

1. 用户选择筛选条件。
2. 系统列出符合条件的产品。
3. 用户可按月付、年付折算月价、CPU、内存、带宽排序。
4. 严格比价时，只把核心规格一致的产品放一组。
5. 近似比价时，必须高亮差异字段。

不要显示“推荐购买”。可以显示“数据仅供筛选参考，实际质量需实测”。

## 11. 后端模块划分

建议目录保持精简：

```text
backend/app/
  api/
    providers.py
    accounts.py
    templates.py
    crawl_runs.py
    products.py
    compare.py
    probes.py
  core/
    config.py
    crypto.py
    errors.py
  runtime/
    template_schema.py
    template_validator.py
    safety.py
    http_client.py
    executor.py
    html_parser.py
    json_parser.py
  normalizer/
    specs.py
    prices.py
    stock.py
    location.py
    offer.py
    coupons.py
    lineage.py
  storage/
    db.py
    artifact_store.py
  probes/
    ping.py
    tcp_connect.py
    http_download.py
    ip_quality.py
  workers/
    crawl_worker.py
    probe_worker.py
```

前端页面：

```text
frontend/src/pages/
  Providers.vue
  Accounts.vue
  Templates.vue
  TemplateTest.vue
  CrawlRuns.vue
  Products.vue
  Probes.vue
  Compare.vue
```

## 12. 数据表：只保留首版必要表

### 12.1 providers

```sql
CREATE TABLE providers (
    id BIGSERIAL PRIMARY KEY,
    provider_key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);
```

### 12.2 account_profiles

```sql
CREATE TABLE account_profiles (
    id BIGSERIAL PRIMARY KEY,
    account_key TEXT UNIQUE NOT NULL,
    provider_key TEXT NOT NULL,
    auth_type TEXT NOT NULL,
    encrypted_payload JSONB NOT NULL,
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);
```

### 12.3 templates

```sql
CREATE TABLE templates (
    id BIGSERIAL PRIMARY KEY,
    template_id TEXT NOT NULL,
    version TEXT NOT NULL,
    provider_key TEXT,
    template_type TEXT NOT NULL,
    content_yaml TEXT NOT NULL,
    validation_status TEXT DEFAULT 'unknown',
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(template_id, version)
);
```

### 12.4 products

```sql
CREATE TABLE products (
    id BIGSERIAL PRIMARY KEY,
    provider_key TEXT NOT NULL,
    product_key TEXT NOT NULL,
    external_id TEXT,
    name TEXT NOT NULL,
    category TEXT,
    product_url TEXT,
    first_seen_at TIMESTAMPTZ DEFAULT now(),
    last_seen_at TIMESTAMPTZ DEFAULT now(),
    status TEXT DEFAULT 'active',
    UNIQUE(provider_key, product_key)
);
```

### 12.5 product_snapshots

```sql
CREATE TABLE product_snapshots (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT REFERENCES products(id),
    provider_key TEXT NOT NULL,
    captured_at TIMESTAMPTZ DEFAULT now(),
    template_id TEXT,
    template_version TEXT,

    raw_fields JSONB NOT NULL,
    normalized_offer JSONB NOT NULL,
    raw_artifacts JSONB,
    parse_warnings JSONB,

    region TEXT,
    line_type TEXT,
    cpu_cores NUMERIC,
    memory_gb NUMERIC,
    disk_total_gb NUMERIC,
    bandwidth_mbps NUMERIC,
    traffic_gb NUMERIC,
    defense_gbps NUMERIC,
    monthly_price NUMERIC,
    annually_price NUMERIC,
    reseller_monthly_price NUMERIC,
    coupon_codes JSONB,
    stock_status TEXT,
    stock_quantity NUMERIC,
    datacenter TEXT,
    cpu_frequency_ghz NUMERIC,
    uplink_mbps NUMERIC,
    downlink_mbps NUMERIC,
    os_options JSONB,
    upstream_provider TEXT,
    reseller_level TEXT,
    test_ips JSONB,
    currency TEXT
);
```

### 12.6 probe_results

```sql
CREATE TABLE probe_results (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT REFERENCES products(id),
    provider_key TEXT NOT NULL,
    test_ip TEXT,
    probe_type TEXT NOT NULL,
    result_json JSONB NOT NULL,
    status TEXT NOT NULL,
    tested_at TIMESTAMPTZ DEFAULT now()
);
```

### 12.7 crawl_runs

```sql
CREATE TABLE crawl_runs (
    id UUID PRIMARY KEY,
    provider_key TEXT NOT NULL,
    account_key TEXT,
    template_id TEXT NOT NULL,
    template_version TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    request_count INT DEFAULT 0,
    raw_product_count INT DEFAULT 0,
    normalized_count INT DEFAULT 0,
    failed_count INT DEFAULT 0,
    error_message TEXT
);
```

## 13. 模板校验必须详细实现

### 13.1 Schema 校验

导入模板时检查：

1. `id`、`version`、`type`、`provider_key`、`base_url` 必填。
2. `type` 只能是 `html`、`api`、`mixed`。
3. `safety.readonly` 必须为 true。
4. `request.entrypoints` 至少一个。
5. `parser.list` 必须存在。
6. `name` 和 `price_text` 必须 required。
7. 每个字段 type 必须在支持列表中。
8. HTML 字段必须有 selector。
9. JSON 字段必须有 path 或 root_path。
10. detail 启用时必须有 `url_from_field` 或固定 `url`。

### 13.2 Safety 校验

导入和运行时都检查：

1. 非登录场景不允许 POST/PUT/PATCH/DELETE。
2. URL 不允许包含 blocked keywords。
3. URL 必须属于 base_url 域名。
4. 不允许访问 invoice、ticket、profile、balance。
5. 不允许模板定义支付、订单提交、续费、取消服务相关入口。

### 13.3 Fixture 回放测试

模板测试至少输出：

```json
{
  "success": true,
  "raw_product_count": 8,
  "normalized_count": 8,
  "field_hit_rate": {
    "name": 1.0,
    "price_text": 1.0,
    "summary": 0.875,
    "stock_text": 0.75
  },
  "spec_hit_rate": {
    "cpu_cores": 1.0,
    "memory_gb": 1.0,
    "disk_total_gb": 0.875,
    "bandwidth_mbps": 1.0
  },
  "warnings": [
    "1 个商品未识别硬盘容量",
    "2 个商品未识别库存状态"
  ]
}
```

建议阈值：

- name 命中率 100%。
- price_text 命中率 ≥ 95%。
- CPU/内存/硬盘/带宽核心规格命中率 ≥ 80%。
- 商品数量明显为 0 时禁止保存为可用模板。

## 14. 开发阶段

不做工期，只做开发顺序。

### 阶段 1：基础骨架

- 后端 API 工程。
- 前端 WebUI 工程。
- 数据库迁移。
- 配置、日志、错误码。
- providers、account_profiles、templates 基础 CRUD。

### 阶段 2：模板导入与校验

- YAML 解析。
- Schema 校验。
- Safety 校验。
- 模板版本管理。
- 模板测试页面雏形。

### 阶段 3：HTTP Runtime

- 只读 HTTP Client。
- Header/Cookie 注入。
- entrypoints 请求。
- detail 请求。
- 请求安全拦截。
- raw artifact 保存。

### 阶段 4：Parser Engine

- HTML text/text_list/attr/html。
- JSON json_path/concat_json_paths。
- regex 后处理。
- 字段 required 校验。
- list/detail raw_fields 合并。

### 阶段 5：Normalizer Engine

- CPU、频率、内存、硬盘、存储类型、上/下行带宽、流量、防御、IP 解析。
- 地区、机房、线路识别。
- 价格周期、优惠码、代理价格解析。
- 库存状态和库存数量解析。
- 装机系统列表解析。
- 供应商/上游/代理层级溯源字段解析。
- 生成 NormalizedOffer。

### 阶段 6：采集任务闭环

- crawl_runs。
- products upsert。
- product_snapshots 写入。
- 采集日志。
- 失败原因分类。
- 模板测试完整回放。

### 阶段 7：商品库与比价 UI

- 商品筛选。
- 多字段排序。
- 严格比价。
- 近似比价与差异高亮。
- 查看 raw_fields、source、artifact。
- CSV/Excel 导出。

### 阶段 8：测试 IP 与基础网络检测

- 识别模板提供的测试 IP 和测试文件 URL。
- 实现 ping、TCP connect、HTTP 下载测速。
- 预留 IP 质量第三方 API 对接。
- 保存 probe_results。
- WebUI 展示检测结果和检测时间。

### 阶段 9：可用性增强

- 定时采集。
- 失败重试。
- 价格变化 diff。
- 库存变化 diff。
- 模板测试报告保存。
- 常用通用模板示例。

## 15. MVP 验收标准

首版只要满足以下条件即可审查：

1. 能新增 Provider。
2. 能导入 no_auth / cookie_auth 请求资料。
3. 能导入 YAML 模板。
4. 能拒绝危险模板。
5. 能用 fixture 测试模板。
6. 能对真实 URL 执行 GET 采集。
7. 能解析 HTML 商品卡片。
8. 能解析 JSON 商品列表。
9. 能标准化地区、机房、CPU、频率、内存、存储、上/下行带宽、价格、优惠码、库存。
10. 能保存供应商来源、平台代理价、产品和快照。
11. 如果模板提供测试 IP，能执行基础连通性检测并保存结果。
12. 能在 WebUI 里筛选商品。
13. 能按价格和核心规格排序。
14. 能查看原始字段和来源 URL。
15. 能导出 CSV。

不属于 MVP：

- 自动生成模板。
- 浏览器自动化。
- 脚本模板沙箱。
- 自动登录复杂验证码。
- 大厂云动态套餐。
- 购买建议或评分。

## 16. 给外部 AI 生成模板的提示词

```text
请根据我提供的 HAR / DOM / HTML / JSON，生成一个 IDC 固定套餐采集模板。

要求：
1. 不要生成爬虫代码。
2. 只输出符合 YAML 规范的模板。
3. 模板必须包含 id、name、version、type、provider_key、base_url、safety、request、parser、normalizer。
4. 默认只允许 GET / HEAD。
5. 不得包含支付、下单、续费、提交订单、发票、工单、余额、用户资料相关接口。
6. 商品以固定套餐为主，不处理复杂配置组合。
7. 必须解析 name、price_text、summary 或 full_spec_text。
8. 如果存在详情页，必须解析 detail_url。
9. 如果存在库存文字，必须解析 stock_text。
10. 标准化目标字段包括 region、datacenter、line_type、cpu_cores、cpu_frequency_ghz、memory_gb、system_disk_gb、data_disk_gb、disk_type、bandwidth_mbps、uplink_mbps、downlink_mbps、traffic_gb、ip_count、defense_gbps、os_options、coupon_codes、stock_quantity、reseller_prices、upstream_provider、test_ips、monthly_price、annually_price。
11. selector 尽量使用稳定 class 或语义标签，不要使用过长 nth-child。
12. 输出 YAML，不要解释。
```

## 17. 最终总结

本项目真正要做细的是：

```text
模板规范 + 字段对接 + 模板校验 + 模板运行时 + 产品标准化 + 快照留痕 + 可选网络检测 + 比价 UI
```

不要把精力分散到自动生成模板、复杂浏览器自动化、平台化扩展、购买推荐等方向。只要用户能把外部准备好的模板和账号数据导入进来，程序能稳定执行、标准化、保存、筛选、比价，这个工具的核心价值就成立。
