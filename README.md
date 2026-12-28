# blog_dist

> 项目原创内容采用 [MIT 许可证](LICENSE)。第三方代码、依赖和资源保留各自的许可证与版权声明。

## 发布与验证

本仓库保存 VitePress v1.6.3 已生成的静态站点（HTML、样式、图片和模块），没有 npm 项目、锁文件或 VitePress 源码，不能在这里重新构建。若要完整重新构建，应维护对应源码项目，再更新这里的生成产物。

GitHub Actions 用 Python 标准库准备独立发布目录，按实际 Pages base path 校正旧的 /blog/ 资源路径、路由和导航。原图从同一账号的 blog_try 归还；只剔除没有任何对应页面的 7 个模板导航地址，原有 HTML 页面和正文仍在仓库及发布包中。所有页面、静态引用和动态路由同时通过静态检查，并在 Chrome 中验证实际加载和路由交互，只有 main 运行成功才部署。

本地复测（在仓库根目录运行，Python 3.9+、Chrome 和 ChromeDriver；输出目录须不存在）：

```bash
python3 scripts/prepare_pages.py --base /blog_dist/ --output /tmp/blog-verify
chromedriver --port=9515
# 另开终端：
python3 scripts/browser_check.py --base /blog_dist/ --site /tmp/blog-verify
```
