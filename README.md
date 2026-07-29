# Z-Factory 流程导入器

把**外部 RPA 流程**(文件夹或 zip)导入**社区版实在智能 Z-Factory** 的小 Web 工具:自动解压 / 复制 / 改名 / 挂到指定账号 / 可选降版本,**全程可一键回滚**。

> 适用场景:社区版"导入外部流程"按钮被禁。本工具不处理加密的 `.sz` 流程包(那正是被禁的部分),需要的是**解压后的源文件夹**或**其 zip**。

---

## 它解决了什么

社区版项目列表由 `sqlite.db` 的三张表决定(`application` / `application_package` / `user_application_relation`)。光把文件夹丢进 `applications/` 不够,还要在库里把它挂到某个 userId 名下才会显示。本工具把这个流程可视化、安全化、可回滚。

## 功能一览

- **源分析**:粘贴文件夹或 zip 路径 → 自动识别类型、检查 `main.sz`、读出版本与组件版本、给出警告(加密 `.sz` 直接拒绝)。
- **账号选择**:卡片式列出本机所有 userId,带「登录名 · 项目数 · 最近活动 · 本机是否登录过」,设计器开着时自动标出"当前登录"账号。
- **版本适配**:版本字段默认从文件读取;可手动改,也可「一键适配当前版本」——自动读出本机 Z-Factory 版本并填入(或自己在输入框填目标版本再适配)。
- **预览 + 导入**:预览展示目标文件夹名、applicationId(冲突自动重生)、版本变更;确认后才落盘。
- **一键回滚**:每次导入记账(时间 / 账号 / 文件夹 / id / 版本 / 备份),历史表里随时回滚。
- **终极还原**:每次导入自动全量备份 `sqlite.db`,需要时可整体还原。

## 安全设计

- **Z-Factory 运行时禁止写入**:检测到设计器在跑就拒绝导入/回滚/还原(避免被回写覆盖)。
- **事务写库**:三条 INSERT 一个事务,失败全回滚并清理已复制的文件夹。
- **id 冲突处理**:原 applicationId 已存在则自动生成新 id 并写回 `szrpa.json`。
- **路径安全**:项目文件夹只允许落在 `applications/` 下。
- **回滚不误伤**:回滚只删本 userId 的关联行;仅当没有其他账号引用时才删全局行。
- **全量备份**:每次导入单独备份 `sqlite.db`。

## 快速开始

### 1. 安装依赖
```bat
pip install -r requirements.txt
```
(Python 3.9+;建议 3.10/3.11)

### 2. 一键启动(推荐)
双击项目根目录的 **`start.bat`**,它会:
1. 检测 Python;
2. 检测依赖(缺了自动装);
3. 选空闲端口(默认 8722,被占用则 +1);
4. 启动服务并自动打开浏览器。

启动后访问控制台显示的地址(如 `http://127.0.0.1:8722`)。

### 3. 手动启动
```bat
python -m uvicorn app.main:app --host 127.0.0.1 --port 8722
```

## 使用步骤

1. **分析源**:粘贴 文件夹/zip 路径 → 点「分析」。
2. **选账号**:点一张 userId 卡片。
3. **版本**(可选):「一键适配当前版本」,或手动改字段。
4. **预览 → 导入**:确认无误后导入(导入前请**完全退出 Z-Factory**)。
5. **回滚**:需要时在历史表点「回滚」。

## 数据存放位置

工具自身的状态默认放在 Z-Factory 数据目录下,与本仓库代码分离(上传代码不会带这些数据):

| 数据 | 位置 |
|---|---|
| 导入历史(账本) | `%APPDATA%\Z-Factory\zfactory-importer\ledger.json` |
| 数据库全量备份 | `%APPDATA%\Z-Factory\zfactory-importer\backups\` |
| zip 解压临时目录 | `%APPDATA%\Z-Factory\zfactory-importer\work\` |

> **界面上也会实时显示这两处路径**:
> - 「导入历史」卡片顶部显示账本文件路径;
> - 「数据库全量备份」卡片顶部显示备份目录路径。
>
> 方便随时定位、复制,或在清理/迁移时找到它们。

可用环境变量覆盖:
- `ZFG_DATA_DIR`:Z-Factory 数据目录(默认 `%APPDATA%\Z-Factory`)
- `ZFI_DATA_DIR`:本工具状态目录(默认上面那个 `zfactory-importer`)

## 目录结构
```
app/
  main.py          FastAPI 路由与启动
  config.py        数据目录探测
  users.py         userId 列表 + 登录名/活动/当前登录
  zf_rpc.py        可选:探测当前登录账号(loopback RPC)
  inspect.py       源分析(文件夹/zip/.sz,版本/组件扫描)
  importer.py      核心:plan / execute / rollback / 备份还原
  ledger.py        导入账本
  version.py       本机版本探测(一键适配)
  portpick.py      选空闲端口(供 start.bat 调用)
  models.py        请求模型
  static/          单页前端(index.html / app.js / style.css)
tests/             单元测试(用临时库,不碰真实数据)
start.bat          一键启动
```

## 测试
```bat
python -m pytest -q
```
测试使用临时目录与临时数据库,不会修改真实 Z-Factory 数据。

## 工作原理(简述)

社区版项目可见性 = `applications/` 下的文件夹 + `sqlite.db` 三张表的登记。导入即:
1. 把源复制成 `applications\c_<随机>`(校验不重名);
2. 处理 applicationId 冲突(必要时重生并写回 `szrpa.json`);
3. 按用户改动写版本字段;
4. 在一个事务里向 `application` / `application_package` / `user_application_relation` 各插一行;
5. 全程记账 + 备份,支持精确回滚。

## 许可
仅供学习与内部使用。请遵守实在智能 Z-Factory 的相关使用条款。此项目仅供娱乐，不可用做任何商业活动。
