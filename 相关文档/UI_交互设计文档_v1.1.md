# 智能桌宠 UI/交互设计文档 (UI/UX Design Doc)

| 文档属性 | 内容 |
| :--- | :--- |
| **项目名称** | 智能桌宠 (Smart Desktop Pet) |
| **文档版本** | v1.1 |
| **状态** | **已定稿 (风格A)** |
| **设计者** | UI/UX 设计与交互专家 |
| **依据文档** | 《智能桌宠阶段一需求文档 (PRD)》 |

---

## 1. 需求解构与功能映射 (Decomposition)

基于 PRD 阶段一的核心目标“表现力与感知增强”，我们将功能需求转化为可视化的 UI 组件和交互逻辑。

### 1.1 功能-界面映射表

| ID | 核心功能 | UI 组件/表现形式 | 交互触发源 | 备注 |
| :--- | :--- | :--- | :--- | :--- |
| **F-01** | 动态立绘显示 | **主视窗 (Main View)**<br>- 无边框、背景透明<br>- Live2D 模型渲染区 | 程序启动 / 状态切换 | 需处理鼠标穿透与点击拦截 |
| **F-02** | 视觉跟随 (视线追踪) | **眼球/头部动画**<br>- 实时转向鼠标位置 | 鼠标移动 (Global Mouse Move) | 需平滑过渡，避免鬼畜 |
| **F-03** | 语音/文本输出 | **对话气泡 (Chat Bubble)**<br>- 包含文本内容<br>- 包含情感小图标 (可选) | LLM 回复 / 系统提示 | 需支持打字机效果 |
| **F-04** | 状态反馈 (监听/思考) | **状态指示器 (Status Indicator)**<br>- 监听中：麦克风波纹/图标<br>- 思考中：气泡内的 "..." 动画 | 唤醒词 / 发送消息 | |
| **F-05** | 用户指令输入 | **快捷菜单 (Context Menu)**<br>- 右键触发：设置、退出、重置<br>**输入框 (Input Box)**<br>- 仅在文本模式下显示 | 右键点击 / 唤醒失败降级 | |

---

## 2. 视觉设计规范 (Visual Design Specs)

**已选定风格：方案 A - 二次元沉浸风 (Immersive Anime)**

*   **核心理念**：最大化角色的“陪伴感”，UI 极度克制，仿佛角色真的生活在桌面上。
*   **关键词**：`萌系`、`清透`、`无感UI`

### 2.1 配色方案 (Color Palette)

| 用途 | 色值 (HEX) | 说明 |
| :--- | :--- | :--- |
| **主色 (Primary)** | `#FFFFFF` (纯白) | 用于 UI 背景，通常配合 80%-90% 透明度。 |
| **辅助色 (Secondary)** | `#FFB7C5` (樱花粉) | 用于高亮、强调文字、装饰性图标。 |
| **强调色 (Accent)** | `#87CEEB` (天空蓝) | 用于按钮按下、链接、输入框聚焦。 |
| **文本色 (Text)** | `#4A4A4A` (深灰) | 正文颜色，避免纯黑带来的视觉生硬感。 |
| **阴影色 (Shadow)** | `rgba(0, 0, 0, 0.1)` | 用于气泡和悬浮组件的投影，柔和扩散。 |

### 2.2 字体规范 (Typography)

*   **中文字体**：推荐 **思源黑体 (Source Han Sans)** 或 **圆体 (如 VAG Rounded)**，字重 Regular/Medium。
*   **英文字体**：`Nunito` 或 `Quicksand` (圆润亲和)。
*   **字号阶梯**：
    *   **正文**：14px (气泡内容)
    *   **标题/按钮**：16px
    *   **辅助说明**：12px (状态提示)

### 2.3 组件通用属性

*   **圆角 (Border Radius)**：**20px** (大圆角，胶囊形)。
*   **材质 (Material)**：
    *   **Frosted Glass (毛玻璃)**：背景色白色 80% 透明度 + 背景模糊 (Blur 10px)。
*   **边框 (Border)**：1px 实线，颜色 `#FFFFFF` 或 `#F0F0F0` (极淡)。

---

## 3. 交互逻辑设计 (Interaction Logic)

### 3.1 核心状态机 (State Machine)

```mermaid
stateDiagram-v2
    [*] --> Idle: 启动
    
    state Idle {
        [*] --> Breathing: 默认
        Breathing --> Tracking: 鼠标移动
        Tracking --> Breathing: 鼠标静止
    }
    
    Idle --> Listening: 唤醒词 "Hey Taibai"
    Listening --> Thinking: 语音输入结束
    
    Idle --> Thinking: 文本输入提交
    
    Thinking --> Speaking: LLM 返回结果
    Speaking --> Idle: 播放结束
    
    note right of Idle
        包含随机小动作
        (伸懒腰、打哈欠)
    end note
```

### 3.2 详细交互行为表

| 触发动作 (Trigger) | 当前状态 | 系统判定 (Rules) | 反馈表现 (Feedback) | 对应需求 |
| :--- | :--- | :--- | :--- | :--- |
| **启动程序** | (无) | 初始化成功 | **视觉**：角色淡入 (Fade In, 1s) / 从屏幕底部弹入<br>**动作**：播放 "Hello/Start" 动画<br>**语音**："我来啦！" (可选) | REQ-P1-001 |
| **鼠标悬停** | Idle | 鼠标在角色碰撞箱内 | **动作**：角色视线紧跟鼠标，头部轻微转动<br>**光标**：变为“手型” (Pointer) | REQ-P1-002 |
| **鼠标点击** | Idle | 点击头部 | **动作**：播放 "摸头/开心" 动画<br>**语音**：随机撒娇语音 ("嗯？怎么啦？")<br>**视觉**：鼠标点击处出现爱心粒子特效 | REQ-P1-003 |
| **语音唤醒** | Idle | 检测到 "Hey Taibai" | **状态切换**：Idle -> Listening<br>**视觉**：头部上方出现 **麦克风图标** (跳动动画)<br>**动作**：侧耳倾听姿势 | REQ-P1-005 |
| **发送指令** | Listening | 语音转文字完成 | **状态切换**：Listening -> Thinking<br>**视觉**：气泡显示 "..." (三个点波浪跳动)<br>**动作**：托腮/歪头思考 | REQ-P1-003 |
| **接收回复** | Thinking | LLM返回含 `[Angry]` 标签 | **状态切换**：Thinking -> Speaking<br>**动作**：播放 "生气/叉腰" 动画<br>**视觉**：气泡显示回复文本 (打字机效果)<br>**语音**：TTS 播放回复 | REQ-P1-006 |
| **长时间无操作** | Idle | > 5分钟无交互 | **动作**：播放 "打瞌睡/坐下" 动画<br>**视觉**：透明度降低至 80% (不打扰用户) | 体验优化 |

---

## 4. 关键界面详细描述 (Wireframe Description)

### 4.1 主视窗 (Main Character Window)
*   **布局**：
    *   **核心区**：Live2D 模型渲染，占据窗口 100%，保持原始比例。
    *   **交互区**：定义不可见的点击热区（Head, Body, Arm_L, Arm_R）。
*   **实现建议**：
    *   使用 `QWebEngineView` 加载 HTML，背景设为 `rgba(0,0,0,0)`。
    *   窗口属性：`FramelessWindowHint`, `WindowStaysOnTopHint`, `WA_TranslucentBackground`。

### 4.2 对话气泡 (Chat Bubble)
*   **位置**：动态计算，优先显示在角色头顶右侧；若屏幕空间不足，自动调整至左侧。
*   **样式**：
    *   **背景**：`rgba(255, 255, 255, 0.9)` + `backdrop-filter: blur(10px)`。
    *   **圆角**：`20px`。
    *   **阴影**：`0px 4px 15px rgba(0, 0, 0, 0.1)`。
    *   **小三角**：指向角色嘴部，圆角处理。
*   **动效**：
    *   **进场**：`transform: scale(0.8) -> scale(1.0)`, `opacity: 0 -> 1` (Spring 弹性曲线)。
    *   **退场**：`opacity: 1 -> 0` (Fade Out, 0.3s)。

### 4.3 输入栏 (Input Bar)
*   **触发**：双击角色身体区域 / 唤醒失败后手动点击托盘图标。
*   **样式**：
    *   **整体**：悬浮于角色正下方 20px 处，宽度 280px，高度 40px。
    *   **输入框**：白色胶囊背景，无边框，占位符文字颜色 `#CCCCCC`。
    *   **发送按钮**：圆形按钮 (32x32px)，背景色 `#87CEEB`，内部白色发送图标。
*   **交互**：
    *   按下 Enter 发送。
    *   失去焦点 (Blur) 后 3秒自动消失。

### 4.4 快捷菜单 (Context Menu)
*   **触发**：右键点击角色任意区域。
*   **样式**：
    *   纯白背景，圆角 12px，每行高度 36px。
    *   悬停项背景变色 `#F5F5F5`。
*   **菜单项**：
    *   🔧 设置 (Settings)
    *   🔄 重置状态 (Reset)
    *   ❌ 退出 (Exit)

---

## 5. 资源需求清单 (Asset List)

为了实现上述设计，需准备以下资源：

1.  **Live2D 模型**：包含 Idle, Listening, Thinking, Speaking, Angry, Happy 等动作。
2.  **图标 (SVG)**：
    *   麦克风 (Microphone)
    *   发送 (Send)
    *   设置 (Settings), 退出 (Exit)
    *   爱心粒子 (Heart Particle)
3.  **字体文件**：思源黑体 (SourceHanSansCN-Regular.otf)。
