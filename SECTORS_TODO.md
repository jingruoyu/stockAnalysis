# 板块预测功能待实现

## 当前状态
- 配置文件中已有 `focus_sectors` 列表
- 数据库和API暂不支持板块数据

## 需要实现的步骤

### 1. 数据库层面
在 `src/database/core.py` 中添加：
- `sectors` 表：存储板块信息
- `sector_predictions` 表：存储板块预测结果
- `sector_news` 表：板块相关新闻

### 2. 数据获取层面
在 `src/tools.py` 中添加：
- `get_sector_news()`: 获取板块相关新闻
- `get_sector_info()`: 获取板块基本信息和趋势

### 3. MCP Server
在 `mcp_server.py` 中添加：
- `fetch_sector_analysis()`: 获取板块分析数据
- `save_sector_prediction()`: 保存板块预测结果

### 4. Dashboard API
在 `dashboard/server/server.js` 中添加：
- `GET /api/sectors`: 获取所有板块列表
- `GET /api/sectors/:id/predictions`: 获取特定板块的预测

### 5. Dashboard前端
在左侧面板添加板块分组，与股票分开显示

## 快速方案（当前可用）
暂时不实现完整的板块预测，只展示个股数据。配置文件中的 `focus_sectors` 可以用于：
- 未来的功能扩展
- LLM分析时的行业背景参考
