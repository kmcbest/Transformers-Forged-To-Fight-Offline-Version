// Newly authored. Displays the active quest's localized title in the top-right area of QuestboardHud
// (below the top currency bar, right-aligned). Compiled into Assembly-CSharp.
using System;
using UnityEngine;

public class TftfQuestTitleHud : MonoBehaviour
{
    private GameObject _root;
    private UITexture _bg;
    private UILabel _label;
    private Texture2D _solidTex;
    private string _pendingTitle;
    private bool _visible;
    private bool _built;
    private int _lastW;
    private int _lastH;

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
            SetVisible(false);
            return;
        }

        Quests.Summary summary = config.activeQuest.data;
        string rawName = summary.friendlyName;
        if (string.IsNullOrEmpty(rawName))
        {
            SetVisible(false);
            return;
        }

        string title = TftfMuseumOverlay.LocalizeStoryTitle(rawName);
        if (string.IsNullOrEmpty(title)) title = rawName;

        if (summary.category == "Story" && summary.actIndex > 0 && summary.chapterIndex > 0 && summary.questIndex > 0)
        {
            _pendingTitle = string.Format("第{0}幕 {1}-{2} · {3}", summary.actIndex, summary.chapterIndex, summary.questIndex, title);
        }
        else
        {
            _pendingTitle = title;
        }

        _visible = true;
        if (!_built) TryBuild();
        ApplyState();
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
    }

    private void OnDestroy()
    {
        if (_root != null)
        {
            Destroy(_root);
            _root = null;
        }
        if (_solidTex != null)
        {
            Destroy(_solidTex);
            _solidTex = null;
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

        _solidTex = new Texture2D(1, 1, TextureFormat.RGBA32, false);
        _solidTex.SetPixel(0, 0, Color.white);
        _solidTex.Apply();

        _root = NGUITools.AddChild(gameObject);
        _root.name = "TftfQuestTitleHud";
        _root.layer = gameObject.layer;
        _root.AddComponent<UIPanel>().depth = maxDepth + 8;

        GameObject bgGo = NGUITools.AddChild(_root);
        bgGo.name = "Bg";
        bgGo.layer = gameObject.layer;
        _bg = bgGo.AddComponent<UITexture>();
        _bg.mainTexture = _solidTex;
        Shader uiSh = Shader.Find("EBG/UI/BlendColored");
        if (uiSh != null) _bg.shader = uiSh;
        _bg.color = new Color(0.03f, 0.08f, 0.14f, 0.72f);
        _bg.width = 440;
        _bg.height = 46;
        _bg.depth = 1;

        GameObject lblGo = NGUITools.AddChild(_root);
        lblGo.name = "TitleLabel";
        lblGo.layer = gameObject.layer;
        _label = lblGo.AddComponent<UILabel>();
        _label.trueTypeFont = font;
        _label.fontSize = 24;
        _label.alignment = NGUIText.Alignment.Right;
        _label.overflowMethod = UILabel.Overflow.ShrinkContent;
        _label.width = 412;
        _label.height = 38;
        _label.depth = 2;
        _label.color = new Color(0.94f, 0.98f, 1f, 0.98f);
        _label.effectStyle = UILabel.Effect.Outline;
        _label.effectColor = new Color(0f, 0f, 0f, 0.85f);

        _built = true;
        ApplyState();
        Place();
        return true;
    }

    private void ApplyState()
    {
        if (!_built || _root == null) return;
        _root.SetActive(_visible);
        if (_label != null && _pendingTitle != null)
        {
            _label.text = _pendingTitle;
        }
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
        float x = tr.x - 24f - _bg.width * 0.5f;
        float y = tr.y - 106f;
        _bg.transform.localPosition = new Vector3(x, y, 0f);
        _label.transform.localPosition = new Vector3(x - 4f, y, 0f);
    }
}
