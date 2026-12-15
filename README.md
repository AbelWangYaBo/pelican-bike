# 雷霆闪光超绝豪华鹈鹕骑自行车

一只戴皇冠、披红斗篷、夹单片眼镜的鹈鹕，骑着镀金自行车，在带跑马灯的镜面大理石舞台上迎着闪电兜圈。

在线演示：<https://abelwangyabo.github.io/pelican-bike/>

三样产出，共用同一个模型、同一份分镜、同一批雷击和同一段雷声：

| 产出 | 在哪 | 怎么来的 |
|---|---|---|
| 可交互网页（展演 / 操控） | `pnpm dev` | three.js 实时渲染 Blender 导出的 GLB |
| 成片 · three.js 版 | `data/out/pelican-film-threejs.mp4` | 网页场景按帧截取（`?film=1`） |
| 成片 · EEVEE 版 | `data/out/pelican-film-blender.mp4` | Blender 场景离线渲染 |

成片 1920×1080、30fps、15 秒无缝循环，四个镜头：摇臂全景 → 低机位跟拍 → 面部特写 → 拉回全景。无字幕。

## 快速开始

只想跑网页，需要 Node 22+ 和 pnpm——模型、贴图、雷声都已经在仓库里：

```sh
pnpm install
pnpm dev          # 打开 http://127.0.0.1:5173
```

要重新生成这些资源或渲染成片，另需 Blender 5.3（默认找 `/Applications/Blender.app`，其它位置用环境变量 `$BLENDER`）：

```sh
pnpm setup        # 模型 + 动画、舞台贴图、雷声、测试夹具
```

`data/` 是生成物（帧、成片、截图、.blend），不进版本库，删掉重跑即可。

## 操作

- **展演**（默认）：鹈鹕自己沿圆环骑行，镜头跟随，可拖动旋转、滚轮缩放，闲置时缓慢环绕；每 2.5–4 秒自动落雷
- **Tab** 或右上角按钮：切到**操控**——`W/↑` 加速、`S/↓` 刹车、`A/D`、`←/→` 转向，最高约 40 km/h，追尾镜头
- **空格** 或 ⚡ 按钮：一道闪电劈中皇冠；**点击地面**：在点击处召雷
- **M** 或 🔊 按钮：静音

地面无限延伸，没有边界和碰撞；骑出光环只会变暗。

## 成片

```sh
# three.js 版：约 15 秒截完 450 帧，再编码配雷声
pnpm film:capture && pnpm film:encode:threejs

# EEVEE 版：搭场景、渲染（M4 上约 20 分钟）、编码
pnpm film:scene && pnpm film:render && pnpm film:encode:blender

# 检查：容器结构、时长、帧数、循环是否闭合，并出一张抽帧拼图
pnpm film:check:threejs
pnpm film:check:blender

# 两条管线对表：每次落雷的闪光帧、每个切镜帧是否一致
pnpm film:compare
```

渲染中断后重跑 `pnpm film:render` 会接着渲，已有帧不覆盖。

## 部署

推送到 `master` 会由 `.github/workflows/pages.yml` 自动构建并发布到 GitHub Pages。站点不假定自己部署在域名根目录：资源地址都相对页面本身（`src/assets.js`），本地和 Pages 的子路径下是同一套构建。

```sh
pnpm pages:check      # 先构建，再按 Pages 的方式（挂在 /pelican-bike/ 子路径下）加载一遍
node scripts/pages-check.mjs https://abelwangyabo.github.io/pelican-bike/    # 直接检查线上
```

## 结构

```
blender/
  build_asset.py        鹈鹕 + 自行车 + 2.5 秒骑行循环 → public/models/*.glb
  make_textures.py      大理石、天空（两条管线共用）   → public/textures/
  synth_thunder.py      四段程序化雷声                 → public/audio/
  build_film.py         按 film.json 搭 EEVEE 场景（镜头、舞台、闪电、火花、调色）
  render_film.py        逐镜头渲染（切镜首帧关运动模糊）
  encode_film.py        序列帧 + 雷声 → MP4（两条管线共用）
  pelib/                几何、材质、闪电生成器、镜头数学、粒子（多为纯 Python，可单测）
public/
  film.json             分镜与雷击时间表：网页、Blender、测试都读它
  models/ textures/ audio/
src/
  assets.js             public/ 下资源的地址：相对站点根目录，Pages 的子路径下同样可用
  main.js               装配、逐步模拟、?film=1 逐帧接口
  ride.js               骑行模型、自动驾驶、成片路径（纯函数）
  film.js               镜头机位、雷击落点、雷声提示（纯函数）
  stage.js rider.js camera.js input.js audio.js ui.js
  fx/                   闪电、电弧、拖尾、火花、速度线
scripts/                Blender 调用、浏览器驱动、逐帧截取、成片检查与对表、Pages 检查
tests/                  node --test：闪电生成器与 Blender 逐点一致、骑行模型、镜头数学
.github/workflows/      Pages 部署
```

## 两条成片管线

共享：模型与角色动画（GLB 里的 `ride` 片段）、舞台贴图、`public/film.json`（镜头与雷击时刻）、闪电形状（同一个生成器和随机种子）、雷声文件与 cue 时刻。

各自实现：渲染本身，以及电弧、拖尾、火花这类每帧都变的细节——它们在两边是各自的随机序列，统计上相似但不逐帧相同。EEVEE 版多了真实反射、体积光和景深；three.js 版更干净锐利。速度线只在网页版里，EEVEE 版没有。

## 验证

```sh
pnpm test          # 22 项：生成器一致性、骑行与自动驾驶、分镜数学与 Blender 侧一致
pnpm shots         # 无头 Chrome 里真实操作一遍：入场、落雷、Tab 切换、加速转向、手机尺寸
pnpm audio:check   # 雷声：采样率、时长、峰值、淡出、远近音色
pnpm cases         # 需求没写明的行为，逐条跑给用户确认
pnpm pages:check   # 构建后按 Pages 的子路径方式加载一遍：能入场、画面不空白
```

`pnpm shots`、`pnpm cases` 和 `pnpm pages:check` 遇到任何控制台报错、页面异常、请求失败或 404 之类的错误响应都会以非零退出。

## 已知取舍

- 倾斜角按物理公式算出后乘了 0.6：圆环上真实的 24° 在卡通比例下显得过头
- 成片有闪电爆闪；开头卡片上有一行提示。结尾三连击间隔已放宽到 0.6 秒
- 雷声只做了数值检查，没有人耳听过
