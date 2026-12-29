# ZotLink 0.9.0

## 1. Windows 文件夹与 Zotero 分类双向同步

- 在 Zotero 中新建、重命名或移动分类，对应的 Windows 文件夹同步更新。
- 在 Windows 中重命名或移动已关联的文件夹，对应的 Zotero 分类、子分类路径及附件链接同步更新。
- 删除 Zotero 分类时，自动清理对应的空文件夹。
- 在 Windows 中删除文件夹时，可同步将对应分类及其独属条目移入 Zotero 回收站（默认关闭）。

## 2. Windows 文件与 Zotero 链接附件双向同步

- Zotero 运行期间，ZotLink 实时监听附件根目录内的变化。已记录机内码的文件在 Windows 中改名或移动后，自动更新附件名称、链接路径及分类归属，无需再次点击附件触发修复。
- 多分类文献的主文件与快捷方式分身均支持移动同步，自动调整分类归属，并支持主次换位。
- 在 Windows 中删除 PDF 时，可同步回收对应条目，或根据多分类归属切换主文件位置（默认关闭）。

## 3. 在 Windows 中右键将 PDF 添加到 Zotero

- 在资源管理器中右键 PDF，选择 **Add PDF to Zotero**，即可将文献录入文件所在目录对应的 Zotero 分类。
- 根据机内码、DOI 或 ISBN 查重，以链接附件形式添加。
- 支持从 Windows 文件夹或 PDF 直接定位并高亮 Zotero 中对应的分类或文献条目。

## 4. 其他新增功能与优化

- **Zotero 11 兼容**　支持 Zotero 10 和 11。
- **AI 操作接口**　提供标准化的文献文件操作入口及[调用文档](https://github.com/Yihtsy/ZotLink/blob/v0.9.0/AI_INTEGRATION.md)，方便 AI 助手参与文献管理。
- **启动检查及其他优化**　启动时按机内码检查并修复 Zotero 关闭期间发生的文件及文件夹路径变化，优化导入、查重及批量处理性能，修复多项已知问题。

[详细更新日志](https://github.com/Yihtsy/ZotLink/blob/v0.9.0/VERSION_LOG.md) · [功能手册](https://github.com/Yihtsy/ZotLink/blob/v0.9.0/USER_MANUAL.md)
