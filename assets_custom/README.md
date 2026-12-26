# Custom Character Local Assets (`assets_custom/`)

正向工程原创/自定义角色的本地资产根目录（与外部 `TFTF-blender/assets_redeco/` 解耦）。

- `bundles/`：放置角色 `.assetbundle`（打包时最高优先级嵌入 `museum_overlay/`）。
- `portraits/`：放置角色头像 `.png` / `.jpg`（打包时最高优先级嵌入 `museum_overlay/portraits/`）。

> `bundles/` 与 `portraits/` 已被 `.gitignore` 忽略，二进制资产不会进入 Git 仓库。
> 内测新角色时请使用 `python tools/build_standalone_1_0.py --beta` 打包独立共存包名 `com.tftf.revival.beta`。
