// Newly authored. Displays the active quest's title, mission index, and exploration %
// in the top-right area of QuestboardHud (below the top currency bar), matching the
// original 9.2.0 left-to-right translucent black gradient panel. Compiled into Assembly-CSharp.
using System;
using UnityEngine;

public class TftfQuestTitleHud : MonoBehaviour
{
    private GameObject _root;
    private UITexture _bg;
    private UILabel _nameLabel;
    private UILabel _missionLabel;
    private UILabel _pctLabel;
    private UILabel _exploredLabel;
    private Texture2D _gradTex;

    private Quests.ActiveQuest _activeQuest;
    private string _pendingName;
    private string _pendingMission;
    private string _pendingPct;
    private bool _visible;
    private bool _built;
    private int _lastW;
    private int _lastH;
    private float _nextPctPoll;

    public static void Show(QuestboardHud hud, QuestboardHud.QuestboardConfig config)
    {
        if (hud == null) return;
        TftfQuestTitleHud comp = hud.GetComponent<TftfQuestTitleHud>();
        if (comp == null) comp = hud.gameObject.AddComponent<TftfQuestTitleHud>();
        comp.UpdateFromConfig(config);
    }

    public static void Hide(QuestboardHud hud)
    {
        if (hud == null) return;
        TftfQuestTitleHud comp = hud.GetComponent<TftfQuestTitleHud>();
        if (comp != null) comp.SetVisible(false);
    }

    private void UpdateFromConfig(QuestboardHud.QuestboardConfig config)
    {
        if (config == null || config.activeQuest == null || config.activeQuest.data == null || config.activeQuest.isRaid)
        {
            _activeQuest = null;
            SetVisible(false);
            return;
        }

        _activeQuest = config.activeQuest;
        Quests.Summary summary = _activeQuest.data;
        string rawName = summary.friendlyName;
        if (string.IsNullOrEmpty(rawName))
        {
            SetVisible(false);
            return;
        }

        string title = TftfMuseumOverlay.IsChinese()
            ? TftfMuseumOverlay.LocalizeStoryTitle(rawName)
            : (TftfMuseumOverlay.TryLocalize(rawName) ?? rawName);
        if (string.IsNullOrEmpty(title)) title = rawName;
        _pendingName = title;

        bool zh = TftfMuseumOverlay.IsChinese();
        if (summary.questIndex > 0)
        {
            _pendingMission = zh ? string.Format("任务{0}", summary.questIndex) : string.Format("MISSION {0}", summary.questIndex);
        }
        else if (summary.chapterIndex > 0)
        {
            _pendingMission = zh ? string.Format("任务{0}", summary.chapterIndex) : string.Format("MISSION {0}", summary.chapterIndex);
        }
        else
        {
            _pendingMission = zh ? "任务1" : "MISSION 1";
        }

        RefreshPercentText();
        _visible = true;
        if (!_built) TryBuild();
        ApplyState();
    }

    private void RefreshPercentText()
    {
        int pctInt = 0;
        if (_activeQuest != null && _activeQuest.data != null)
        {
            float pct = _activeQuest.GetExplorationPercent();
            int visWalk = _activeQuest.data.visibleWalkableCount;
            if (_activeQuest.map != null && visWalk > 0)
            {
                int unionCleared = 0;
                int dim = _activeQuest.map.gridDimension;
                for (int x = 0; x < dim; x++)
                {
                    for (int y = 0; y < dim; y++)
                    {
                        Quests.MapTile tile = _activeQuest.map.GetTile(x, y);
                        if (tile != null && tile.walkable && !tile.hidden && (tile.cleared || tile.previouslyCleared))
                        {
                            unionCleared++;
                        }
                    }
                }
                float unionPct = (float)unionCleared / (float)visWalk;
                if (unionPct > pct) pct = unionPct;
            }
            pctInt = Mathf.Clamp(Mathf.RoundToInt(pct * 100f), 0, 100);
        }
        _pendingPct = pctInt + "%";
    }

    private void SetVisible(bool show)
    {
        _visible = show;
        if (_root != null) _root.SetActive(show);
    }

    private void Update()
    {
        if (!_visible) return;
        if (!_built && !TryBuild()) return;
        if (Screen.width != _lastW || Screen.height != _lastH)
        {
            Place();
        }
        if (_activeQuest != null && Time.unscaledTime >= _nextPctPoll)
        {
            _nextPctPoll = Time.unscaledTime + 0.5f;
            RefreshPercentText();
            if (_pctLabel != null && _pctLabel.text != _pendingPct)
            {
                _pctLabel.text = _pendingPct;
            }
        }
    }

    private void OnDestroy()
    {
        if (_root != null)
        {
            Destroy(_root);
            _root = null;
        }
        if (_gradTex != null)
        {
            Destroy(_gradTex);
            _gradTex = null;
        }
    }

    private Font FindFont()
    {
        Font fallback = null;
        UILabel[] labels = GetComponentsInChildren<UILabel>(true);
        for (int i = 0; i < labels.Length; i++)
        {
            if (labels[i] == null || labels[i].trueTypeFont == null) continue;
            if (fallback == null) fallback = labels[i].trueTypeFont;
            if (labels[i].trueTypeFont.name.StartsWith("Tecnica", StringComparison.OrdinalIgnoreCase))
            {
                return labels[i].trueTypeFont;
            }
        }
        return fallback;
    }

    private UILabel MakeLine(string name, Font font, int fontSize, Color color, FontStyle style, int depth)
    {
        GameObject go = NGUITools.AddChild(_root);
        go.name = name;
        go.layer = gameObject.layer;
        UILabel lbl = go.AddComponent<UILabel>();
        lbl.trueTypeFont = font;
        lbl.fontSize = fontSize;
        lbl.fontStyle = style;
        lbl.alignment = NGUIText.Alignment.Right;
        lbl.overflowMethod = UILabel.Overflow.ShrinkContent;
        lbl.width = 276;
        lbl.height = fontSize + 8;
        lbl.depth = depth;
        lbl.color = color;
        lbl.effectStyle = UILabel.Effect.Shadow;
        lbl.effectColor = new Color(0f, 0f, 0f, 0.78f);
        lbl.effectDistance = new Vector2(1.5f, 1.5f);
        return lbl;
    }

    private bool TryBuild()
    {
        Font font = FindFont();
        if (font == null) return false;

        int maxDepth = 0;
        UIPanel[] panels = GetComponentsInChildren<UIPanel>(true);
        for (int i = 0; i < panels.Length; i++)
        {
            if (panels[i] != null && panels[i].depth > maxDepth) maxDepth = panels[i].depth;
        }

        // Horizontal left-transparent to right-dark translucent gradient matching 9.2.0 native HUD.
        const int gw = 64;
        _gradTex = new Texture2D(gw, 1, TextureFormat.RGBA32, false);
        _gradTex.wrapMode = TextureWrapMode.Clamp;
        _gradTex.filterMode = FilterMode.Bilinear;
        for (int i = 0; i < gw; i++)
        {
            float t = (float)i / (float)(gw - 1);
            float alpha = Mathf.SmoothStep(0f, 0.72f, t);
            _gradTex.SetPixel(i, 0, new Color(0f, 0f, 0f, alpha));
        }
        _gradTex.Apply();

        _root = NGUITools.AddChild(gameObject);
        _root.name = "TftfQuestTitleHud";
        _root.layer = gameObject.layer;
        _root.AddComponent<UIPanel>().depth = maxDepth + 8;

        GameObject bgGo = NGUITools.AddChild(_root);
        bgGo.name = "Bg";
        bgGo.layer = gameObject.layer;
        _bg = bgGo.AddComponent<UITexture>();
        _bg.mainTexture = _gradTex;
        Shader uiSh = ShaderFallback.Find("Unlit/Transparent Colored");
        if (uiSh == null) uiSh = Shader.Find("Unlit/Transparent Colored");
        if (uiSh != null) _bg.shader = uiSh;
        _bg.color = Color.white;
        _bg.width = 310;
        _bg.height = 148;
        _bg.depth = 1;

        Color textGray = new Color(0.84f, 0.86f, 0.89f, 0.96f);
        Color subGray = new Color(0.76f, 0.79f, 0.83f, 0.92f);
        _nameLabel = MakeLine("NameLabel", font, 23, textGray, FontStyle.Normal, 2);
        _missionLabel = MakeLine("MissionLabel", font, 23, textGray, FontStyle.Normal, 2);
        _pctLabel = MakeLine("PctLabel", font, 28, Color.white, FontStyle.Bold, 2);
        _exploredLabel = MakeLine("ExploredLabel", font, 22, subGray, FontStyle.Normal, 2);
        _exploredLabel.text = TftfMuseumOverlay.IsChinese() ? "已探索" : "EXPLORED";

        _built = true;
        ApplyState();
        Place();
        return true;
    }

    private void ApplyState()
    {
        if (!_built || _root == null) return;
        _root.SetActive(_visible);
        if (_nameLabel != null && _pendingName != null) _nameLabel.text = _pendingName;
        if (_missionLabel != null && _pendingMission != null) _missionLabel.text = _pendingMission;
        if (_pctLabel != null && _pendingPct != null) _pctLabel.text = _pendingPct;
    }

    private void Place()
    {
        if (!_built || _root == null) return;
        Camera cam = NGUITools.FindCameraForLayer(gameObject.layer);
        if (cam == null) return;

        _lastW = Screen.width;
        _lastH = Screen.height;

        Transform t = _root.transform;
        Vector3 tr = t.InverseTransformPoint(cam.ViewportToWorldPoint(new Vector3(1f, 1f, 0f)));

        float bgX = tr.x - _bg.width * 0.5f;
        float bgY = tr.y - 166f;
        _bg.transform.localPosition = new Vector3(bgX, bgY, 0f);

        float textX = bgX - 10f;
        _nameLabel.transform.localPosition = new Vector3(textX, bgY + 46f, 0f);
        _missionLabel.transform.localPosition = new Vector3(textX, bgY + 16f, 0f);
        _pctLabel.transform.localPosition = new Vector3(textX, bgY - 16f, 0f);
        _exploredLabel.transform.localPosition = new Vector3(textX, bgY - 46f, 0f);
    }
}
