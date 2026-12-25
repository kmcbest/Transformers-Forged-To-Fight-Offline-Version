// Single source of truth for the TFTF Offline Revival (Public Beta) YouTube Slideshow.
// Player-focused 12-slide edition with per-feature spotlight and sequential video playlist support.

window.DECK_CONFIG = {
  title: "Transformers: Forged to Fight — Offline Revival (2-in-1 Public Beta)",
  defaultVoice: "en-US-BrianNeural",
  defaultRate: "+0%",
  voiceSamples: [
    {
      id: "en-US-BrianNeural",
      label: "Brian (US · Documentary / Clear) ★ Selected",
      note: "Calm, clear documentary-style delivery (Selected Default)",
      file: "voice_samples/en-US-BrianNeural.mp3"
    },
    {
      id: "en-US-AndrewMultilingualNeural",
      label: "Andrew (US · Warm Tech Narrator)",
      note: "Natural, articulate, balanced YouTube devlog tone",
      file: "voice_samples/en-US-AndrewMultilingualNeural.mp3"
    },
    {
      id: "en-US-GuyNeural",
      label: "Guy (US · Energetic Explainer)",
      note: "Brighter, crisp explainer cadence",
      file: "voice_samples/en-US-GuyNeural.mp3"
    },
    {
      id: "en-GB-RyanNeural",
      label: "Ryan (UK · Studio Presenter)",
      note: "Clean British English, great for calm walkthroughs",
      file: "voice_samples/en-GB-RyanNeural.mp3"
    }
  ]
};

window.SLIDES_DATA = [
  {
    id: "01_intro",
    badge: "01 / OVERVIEW",
    layout: "hero",
    title: "Transformers: Forged to Fight",
    subtitle: "Offline Revival — 2-in-1 Public Beta (Museum + Progression)",
    tags: ["Play Out of the Box", "2-in-1 Standalone", "Full English Localization", "100% Offline"],
    bullets: [
      "Forked from Darabat's open-source revival repository and packaged as a ready-to-play 2-in-1 offline build.",
      "Core preservation work — game data, mechanics info, ideas, and testing — contributed largely by the Chinese player community.",
      "Now in Public Beta with newly completed full English localization, ready to share with the wider global community."
    ],
    mediaSlot: {
      file: "01_title_combat.mp4",
      fallbackImage: "01_title_combat.png",
      kind: "video",
      aspect: "16:9",
      captureHint: "建议录制 10~15 秒高清战斗或主界面实机片段，放入 media_slots/01_title_combat.mp4（或静态截图 .png）"
    },
    narrationEn: "Hello everyone. Today I want to introduce the Public Beta of Transformers: Forged to Fight Offline Revival — a two-in-one standalone build combining both Museum Edition and Progression Edition. This project is forked from Darabat's open-source repository, and the core preservation work — including game data, mechanics research, ideas, and hands-on testing — has been powered largely by players from the Chinese community. With full English localization now complete, we are excited to share it with the wider global community.",
    narrationZh: "大家好。今天我想向大家介绍《变形金刚：百炼为战》离线重生版公测工程——一个集成了“纪念版”与“成长版”的二合一独立版本。本项目 Fork 自 Darabat 的开源仓库，其中的核心游戏保存工作——包括数据整理、机制资料、创意灵感与实机测试——主要由中文社区的玩家们共同贡献。随着全套英文化现已完工，我们很开心把它分享给更广泛的全球社区。"
  },
  {
    id: "02_why_two_editions",
    badge: "02 / TWO EDITIONS IN ONE",
    layout: "split_cards",
    title: "Play Out of the Box — Two Ways to Enjoy",
    subtitle: "Install one standalone app, pick your edition on launch, and jump straight into battle",
    cards: [
      {
        accent: "amber",
        tag: "EDITION A",
        heading: "Museum Edition (Instant Sandbox)",
        desc: "For players who want instant action, maxed-out bots, zero grind, custom matchups, and a proving ground for brand-new fighters."
      },
      {
        accent: "cyan",
        tag: "EDITION B",
        heading: "Progression Edition (RPG Journey)",
        desc: "For players who want to start fresh, pull crystals, level up bots along the classic upgrade curve, and earn their way up."
      }
    ],
    footerNote: "Both editions live side by side with completely separate saves — switch freely whenever you launch.",
    mediaSlot: {
      file: "02_edition_switcher.png",
      kind: "image",
      aspect: "16:9",
      captureHint: "建议截取启动器里“纪念版 vs 成长版（多小号槽位）”切换选单截图，放入 media_slots/02_edition_switcher.png"
    },
    narrationEn: "This build is designed to play right out of the box — just install one app, launch it, and pick how you want to play. When revisiting a live-service game offline, players naturally want two very different things. Some want instant action with every bot unlocked and zero grind. Others want the full progression loop — starting fresh, opening crystals, and building their team. So we put both Museum Edition and Progression Edition into a single app with completely separate save slots.",
    narrationZh: "这个版本主打装上即玩（Play Out of the Box），打开即可直接选择玩法。离线重温这款游戏时，玩家天然有两类诉求：一类想免去养成、全角色满配随时开打；另一类想从零开荒、体验抽卡升级的完整乐趣。因此我们把纪念版和成长版整合在同一个安装包内，且存档彼此独立。"
  },
  {
    id: "03_museum_edition",
    badge: "03 / MUSEUM EDITION",
    layout: "feature_media",
    accent: "amber",
    title: "Museum Edition: Instant Combat & Testing Ground",
    subtitle: "Jump straight into battle — fight whoever you want, with whoever you want",
    bullets: [
      "Full Roster Unlocked: Every bot is ready at max 5-Star, Rank 6, Level 60, Forge 100 with zero resource walls.",
      "Curated Challenge & Fun Maps: A focused set of testing maps, challenge stages, and fun encounters built for quick sessions.",
      "Fight Anyone, Anytime: Paired with a customizable Arena so you can pick your exact opponent and get into battle immediately.",
      "Lab for Brand-New Bots: Museum Edition also serves as the proving ground for newly created bots, keeping this classic game feeling fresh."
    ],
    mediaSlot: {
      file: "03_museum_roster.png",
      kind: "image",
      aspect: "16:9",
      captureHint: "建议截取纪念版里全角色 5★ 满配图鉴界面或趣味/挑战地图界面，放入 media_slots/03_museum_roster.png"
    },
    narrationEn: "Let's look closely at Museum Edition. Every bot is unlocked at maximum power with zero grind, so you can jump straight into combat. Instead of making you slog through long campaigns, Museum Edition focuses on a curated selection of testing maps, challenge stages, and fun encounters, alongside a customizable arena where you pick your opponent. Everything is built so you can get into a fight fast and battle whoever you want. Even better, Museum Edition acts as the proving ground for brand-new bots, keeping the game feeling fresh.",
    narrationZh: "先看纪念版（Museum Edition）：全角色满配解锁、零资源门槛，核心目标就是让你最快进入战斗、想打谁就打谁。它精选了少量测试、挑战与趣味地图，并配有可自定义对手的竞技场。同时，纪念版也是新增机器人的实验田，让这款经典老游戏持续保持新鲜感。"
  },
  {
    id: "04_progression_edition",
    badge: "04 / PROGRESSION EDITION",
    layout: "feature_media",
    accent: "cyan",
    title: "Progression Edition: Low-Grind Single-Player Journey",
    subtitle: "Handcrafted campaign & economy built for fun, paired with the original upgrade curve",
    bullets: [
      "Custom Low-Grind Campaign & Economy: Not the old pay-to-win grind — quests and resource rewards are newly crafted for a fair, enjoyable offline pace.",
      "Authentic Upgrade Curve: Star, Rank, Level, and Forge stat curves faithfully recreate the original game's progression feel.",
      "Journey to Your First 5-Star: Current quests and matched resources guide you all the way to earning your very first 5-Star bot — with more content coming in future updates.",
      "Multiple Save Slots & Classic Touches: Run separate alt profiles anytime, with rotating crystal shops and nostalgic forging details preserved."
    ],
    mediaSlot: {
      file: "04_progression_map.png",
      kind: "image",
      aspect: "16:9",
      captureHint: "建议截取成长版任务地图、轮换水晶商店或角色升级/锻造界面，放入 media_slots/04_progression_map.png"
    },
    narrationEn: "Progression Edition takes a different approach. Rather than copying the old pay-to-win live-service grind, we crafted a dedicated story questline and matching economy designed around a fair, low-grind offline pace. At the same time, the underlying stat and upgrade curves faithfully preserve the original game, so every rank-up and forge feels authentic. Right now, the available quests and resources are tuned to carry you all the way to earning your very first five-star bot, with more chapters and content planned in future updates.",
    narrationZh: "成长版（Progression Edition）并非照搬原版高肝高氪的旧任务，而是按照非氪少肝的思路重新打造了一套剧情关卡与匹配的资源经济；与此同时，角色的升级、升阶与锻造数值曲线完全还原原版手感。目前的内容与资源刚好能陪伴玩家拿到自己的第一个五星机器人，后续还会持续更新。"
  },
  {
    id: "05_feat_showcase",
    badge: "05 / NEW FEATURE · 1 OF 5",
    layout: "feature_media",
    accent: "cyan",
    title: "Interactive Bot Moveset Showcase",
    subtitle: "Admire every combo, weapon, projectile, and transformation from the bot detail screen",
    bullets: [
      "Tap SHOWCASE on any bot to inspect its full combat model with weapons, muzzle flashes, blade trails, and sound effects.",
      "Play 5-Hit Combos, Light & Medium attacks, Heavy Attacks, 3× Ranged volleys, SP1, and SP2 on demand.",
      "Supports Triple-Changer transforms, 0.5× slow-motion or pause, and 360° free camera rotation."
    ],
    mediaSlot: {
      file: "05_moveset_showcase.mp4",
      fallbackImage: "05_moveset_showcase.png",
      kind: "video",
      aspect: "16:9",
      captureHint: "录制 10~15 秒“招式展示模式”实机片段（五连、重击变形、SP1/SP2 或慢放旋转），放入 media_slots/05_moveset_showcase.mp4"
    },
    narrationEn: "Now let's walk through five brand-new features we added on top of the original game. First up is the Interactive Bot Moveset Showcase. Right from the Character Detail screen, you can load any bot in full combat form and trigger five-hit combos, heavy attacks, ranged volleys, special moves, and triple-changer transformations — complete with half-speed slow motion and three-hundred-sixty-degree camera control.",
    narrationZh: "接下来快速介绍五个新增特色功能。第一个是角色详情页内置的“招式展示模式”：一键预览带完整武器与光效的五连、重击、远程三连射、SP1/SP2 与三变变形，并支持 0.5 倍慢放和 360° 自由视角。"
  },
  {
    id: "06_feat_custom_arena",
    badge: "06 / NEW FEATURE · 2 OF 5",
    layout: "feature_media",
    accent: "amber",
    title: "Custom Arena: Pick Your Fighter & Opponent",
    subtitle: "Set up any dream matchup in seconds and jump straight into combat",
    bullets: [
      "Choose your own bot first, then pick the exact opponent you want to face.",
      "Skip menus and random matchmaking — launch straight into the fight immediately.",
      "Perfect for testing ability matchups, practicing dodges, or recreating iconic Transformers duels."
    ],
    mediaSlot: {
      file: "06_custom_arena.mp4",
      fallbackImage: "06_custom_arena.png",
      kind: "video",
      aspect: "16:9",
      captureHint: "录制或截取自定义竞技场选己方、选对手并快速开战的画面，放入 media_slots/06_custom_arena.mp4（或 .png）"
    },
    narrationEn: "Second is the Custom Arena. You pick your own fighter, pick the exact opponent you want to face, and jump straight into battle. Whether you want to test a specific matchup, practice timing your dodges, or recreate an iconic rivalry, you are in the fight within seconds.",
    narrationZh: "第二个是自定义竞技场：先选自己、再选想打的敌人，几秒内直接开战，无论是练手法、测技能克制还是还原经典宿敌对决都非常痛快。"
  },
  {
    id: "07_feat_raid_own_base",
    badge: "07 / NEW FEATURE · 3 OF 5",
    layout: "feature_media",
    accent: "cyan",
    title: "Raid Your Own Base",
    subtitle: "Instantly turn your base layout into a custom playable mini-quest",
    bullets: [
      "Place your favorite defenders and mods in your base, then raid it yourself.",
      "Works like a fast, do-it-yourself mini-quest map whenever you want a fresh multi-fight challenge.",
      "Great for testing defender combinations and enjoying bite-sized custom gauntlets."
    ],
    mediaSlot: {
      file: "07_raid_own_base.mp4",
      fallbackImage: "07_raid_own_base.png",
      kind: "video",
      aspect: "16:9",
      captureHint: "录制或截取突袭自己基地（布置防御并进图挑战）的画面，放入 media_slots/07_raid_own_base.mp4（或 .png）"
    },
    narrationEn: "Third is the ability to Raid Your Own Base. You can arrange your own defenders and then challenge your base directly — essentially building a custom mini-quest map for yourself in seconds. It is a fun way to test defensive setups or create quick, repeatable combat gauntlets.",
    narrationZh: "第三个是“突袭自己基地”：布置好防御机器人后直接亲自下场突袭，相当于几秒钟就给自己定制了一张专属小型任务地图，随时来一场多连战挑战。"
  },
  {
    id: "08_feat_hide_hud",
    badge: "08 / NEW FEATURE · 4 OF 5",
    layout: "feature_media",
    accent: "amber",
    title: "Toggleable Combat HUD",
    subtitle: "Hide health bars and buttons mid-fight for clean screenshots and cinematic clips",
    bullets: [
      "Toggle combat HUD elements on or off directly during a match.",
      "Capture uncluttered, full-screen shots of special attacks, clashes, and dramatic poses.",
      "Built for screenshot fans, wallpaper collectors, and gameplay video creators."
    ],
    mediaSlot: {
      file: "08_hide_hud.mp4",
      fallbackImage: "08_hide_hud.png",
      kind: "video",
      aspect: "16:9",
      captureHint: "录制战斗中一键隐藏/显示 HUD 的前后对比片段或纯无 UI 战斗截图，放入 media_slots/08_hide_hud.mp4（或 .png）"
    },
    narrationEn: "Fourth is a small quality-of-life feature that visual fans love: a toggleable combat HUD. You can hide the health bars and on-screen interface right during a fight, making it effortless to capture clean screenshots and cinematic gameplay footage.",
    narrationZh: "第四个是深受截图党喜欢的“战斗中可隐藏 HUD”：随时一键隐藏血条与界面元素，方便截取无遮挡大片截图或录制干净的实机视频。"
  },
  {
    id: "09_feat_eye_candy",
    badge: "09 / NEW FEATURE · 5 OF 5",
    layout: "feature_media",
    accent: "cyan",
    title: "Eye Candy: Seasonal Touches, VFX & Combiners",
    subtitle: "Extra visual atmosphere bringing the base, maps, and arenas to life",
    bullets: [
      "Seasonal Touches: Gentle falling snow across your base and mission maps for extra atmosphere.",
      "Signature Ability VFX: Eye-catching new visual effects, such as Solus Prime's glowing rune effects.",
      "Spectating Combiners: Towering Combiners watching over the arena in the background during battle."
    ],
    mediaSlot: {
      kind: "video",
      aspect: "16:9",
      file: "09_eye_candy_1.mp4",
      playlist: [
        "09_eye_candy_1.mp4",
        "09_eye_candy_2.mp4",
        "09_eye_candy_3.mp4"
      ],
      fallbackImage: "09_eye_candy.png",
      captureHint: "支持多视频串行轮播！把下雪、赛天骄符文、观战组合金刚等片段依次命名为 09_eye_candy_1.mp4、09_eye_candy_2.mp4、09_eye_candy_3.mp4 放入 media_slots/ 即可自动连续播放"
    },
    narrationEn: "Fifth is pure eye candy — small visual touches that make the world feel alive again. You will spot seasonal snow drifting across the base and mission maps, striking new skill effects like Solus Prime's glowing runes, and towering Combiners spectating from the edge of the battle arena.",
    narrationZh: "第五个是纯粹的视觉彩蛋（Eye Candy）：基地与地图上的季节性飘雪、赛天骄符文等酷炫新技能特效，以及在战场旁霸气观战的巨型组合金刚。"
  },
  {
    id: "10_new_bots_meta",
    badge: "10 / EXPANDING ROSTER",
    layout: "feature_media",
    accent: "amber",
    title: "A Wave of New Bots — Refreshing the Meta",
    subtitle: "Recolors, third-party & AI-generated models, original skills, and Triple-Changers",
    bullets: [
      "Diverse New Models: Classic recolors (like Shattered Glass Optimus & Seekers), third-party models from other games, and AI-generated models.",
      "Original, Creative Kits: Brand-new ability designs tailored to each character rather than simple copy-paste clones.",
      "Triple-Changers Join the Fight: Multi-mode transformations bringing genuinely new mechanics and a refreshing touch to the game's meta."
    ],
    mediaSlot: {
      kind: "video",
      aspect: "16:9",
      file: "10_new_bots_1.mp4",
      playlist: [
        "10_new_bots_1.mp4",
        "10_new_bots_2.mp4",
        "10_new_bots_3.mp4"
      ],
      fallbackImage: "10_new_bots.png",
      captureHint: "支持单视频或多视频串行轮播！把重涂（SG 擎天柱/追踪者）、新模具与三变金刚演示放入 media_slots/10_new_bots_1.mp4（可继续放 _2.mp4 / _3.mp4）"
    },
    narrationEn: "Finally, one of the most exciting parts of this revival is a growing wave of brand-new bots. Through classic recolors like Shattered Glass Optimus and the Seekers, third-party models adapted from other games, and even AI-generated models, the roster keeps expanding. Paired with original, creative ability kits and true Triple-Changers, these additions bring a genuinely refreshing new touch to the game's meta.",
    narrationZh: "最后，最令人兴奋的莫过于源源不断的新机器人：通过经典重涂（如镜像擎天柱、追踪者小队）、来自其他游戏的第三方模具以及 AI 生成模具，搭配原创新颖的技能设计与三变金刚机制，为这款老游戏的 Meta 注入了焕然一新的活力。"
  },
  {
    id: "11_beta_cta",
    badge: "11 / PUBLIC BETA",
    layout: "closing",
    title: "Public Beta — What's Ready & What's Next",
    subtitle: "Playable today, with more content and polish on the way",
    readyItems: [
      "Standalone Android APK — play out of the box on phones & emulators",
      "Museum Edition (custom arena & bot lab) + Progression Edition (journey to your first 5-Star)",
      "Full English localization, Moveset Showcase, Hideable HUD, Eye Candy & new bots"
    ],
    nextItems: [
      "Expanding Progression Edition beyond the first 5-Star milestone",
      "Ongoing bot ability polish, balance tuning, and more new fighters",
      "Continuous bug fixes guided by community feedback"
    ],
    mediaSlot: {
      file: "11_closing_shot.png",
      kind: "image",
      aspect: "16:9",
      captureHint: "建议放一张帅气的角色合照或基地/主界面截图作为片尾视觉，放入 media_slots/11_closing_shot.png"
    },
    narrationEn: "This build is currently in Public Beta. Both Museum Edition and Progression Edition are playable right now — with full English localization, the new Moveset Showcase, Custom Arena, Raid Your Own Base, Hideable HUD, and a growing roster of new bots ready to try. Progression content beyond your first five-star bot and further polish are on the way. Check the links in the description to give it a spin.",
    narrationZh: "目前项目正处于公测阶段：纪念版与成长版均已可直接畅玩，完整英文化、招式展示、自定义竞技场、突袭自己基地、隐藏 HUD 与众多新角色都已实装；拿到第一个五星之后的成长内容与细节打磨也将持续推进，欢迎通过简介链接下载体验。"
  },
  {
    id: "12_disclaimer_feedback",
    badge: "12 / FEEDBACK & DISCLAIMER",
    layout: "split_cards",
    title: "Honest Beta Status & Preservation Disclaimer",
    subtitle: "A community-driven work in progress — your feedback helps make it better",
    cards: [
      {
        accent: "cyan",
        tag: "WORK IN PROGRESS & FEEDBACK",
        heading: "Still Evolving — Feedback Welcome",
        desc: "Despite significant time, effort, and generous contributions from the open-source community, this project still has rough edges, bugs, and incomplete corners that will be improved step by step. Please drop bug reports, device notes, and suggestions in the comments below!"
      },
      {
        accent: "amber",
        tag: "COPYRIGHT & GAME PRESERVATION",
        heading: "Non-Commercial Preservation Notice",
        desc: "This project is strictly a non-commercial, fan-driven effort dedicated to game preservation and archival study. Transformers, Forged to Fight, and all related characters, trademarks, assets, and intellectual property belong solely to their respective copyright holders (Hasbro, Kabam, and associated licensors). No ownership is claimed."
      }
    ],
    footerNote: "Non-commercial fan preservation effort · All rights belong to their respective copyright holders.",
    mediaSlot: null,
    narrationEn: "Before we wrap up, two important notes. First, even though a great deal of effort has gone into this build — and it stands on the shoulders of generous contributions from the open-source community — there are still plenty of bugs and rough edges that need to be refined step by step. If you run into issues or have suggestions, please share them in the comments section below. Second, a clear copyright notice: this project is strictly a non-commercial, fan-driven effort for game preservation. Transformers, Forged to Fight, and all original characters, trademarks, and assets belong entirely to their respective copyright holders. Thank you for watching, and thank you to everyone keeping this game's memory alive.",
    narrationZh: "在结束前补充两点重要说明：第一，尽管本项目投入了大量精力，也得益于开源社区的诸多贡献，但目前仍存在不少问题与不完善之处，需要一步步打磨，非常欢迎大家在评论区反馈 Bug 与建议。第二，郑重声明：本项目仅为爱好者出于游戏保存（Game Preservation）目的的非商业尝试，所有角色、商标、原版资产及相关知识产权均归原版权方（Hasbro、Kabam 及相关权利人）所有。感谢观看！"
  }
];
