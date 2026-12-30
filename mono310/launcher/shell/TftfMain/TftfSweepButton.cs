// Newly authored. Adds a "扫荡 (N体力)" button directly above the Begin Quest button on
// TeamSelectPresentation when the quest has been completed once and exploration < 100%.
// Calls /quests/sweep-info/<qid> and /quests/sweep/<qid> on the local Go server (port 18080).
using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

public class TftfSweepButton : MonoBehaviour
{
    private const string BaseUrl = "http://127.0.0.1:18080";

    private Component _owner;
    private Component _beginBtn;
    private ITeamSelectModel _model;
    private GameObject _sweepBtnGo;
    private UILabel _sweepLabel;
    private UIButton _sweepUiBtn;

    private string _qid;
    private string _setId;
    private bool _visible;
    private bool _eligible;
    private int _energyCost;
    private int _energyBalance;
    private int _minTeamPI;
    private int _recTeamPI;
    private int _explorationPct;
    private bool _busy;

    public static void Attach(TeamSelectPresentation owner, Component beginBtn, ITeamSelectModel model)
    {
        if (owner == null || beginBtn == null || model == null) return;
        TftfSweepButton comp = owner.GetComponent<TftfSweepButton>();
        if (comp == null) comp = owner.gameObject.AddComponent<TftfSweepButton>();
        comp.Setup(owner, beginBtn, model);
    }

    private void Setup(TeamSelectPresentation owner, Component beginBtn, ITeamSelectModel model)
    {
        _owner = owner;
        _beginBtn = beginBtn;
        _model = model;
        EnsureButtonCreated();
        Refresh();
    }

    private void OnEnable()
    {
        if (_model != null && _sweepBtnGo != null)
        {
            Refresh();
        }
    }

    private void EnsureButtonCreated()
    {
        if (_sweepBtnGo != null || _beginBtn == null) return;
        GameObject srcGo = _beginBtn.gameObject;
        Transform parent = srcGo.transform.parent;
        _sweepBtnGo = UnityEngine.Object.Instantiate(srcGo, parent);
        _sweepBtnGo.name = "TftfSweepButton";

        float yOffset = 92f;
        UIWidget w = srcGo.GetComponentInChildren<UIWidget>();
        if (w != null && w.height > 20)
        {
            yOffset = w.height + 16f;
        }
        _sweepBtnGo.transform.localPosition = srcGo.transform.localPosition + new Vector3(0f, yOffset, 0f);
        _sweepBtnGo.transform.localRotation = srcGo.transform.localRotation;
        _sweepBtnGo.transform.localScale = srcGo.transform.localScale;

        _sweepLabel = _sweepBtnGo.GetComponentInChildren<UILabel>(true);
        _sweepUiBtn = _sweepBtnGo.GetComponentInChildren<UIButton>(true);
        if (_sweepUiBtn != null)
        {
            _sweepUiBtn.onClick.Clear();
            EventDelegate.Set(_sweepUiBtn.onClick, OnSweepClicked);
        }
        else
        {
            UIEventListener listener = UIEventListener.Get(_sweepBtnGo);
            listener.onClick = delegate(GameObject go) { OnSweepClicked(); };
        }

        _sweepBtnGo.SetActive(false);
    }

    public void Refresh()
    {
        if (_model == null || _model.QuestSummary == null)
        {
            SetButtonVisible(false);
            return;
        }
        Quests.Summary qs = _model.QuestSummary;
        if (qs.isRaid || qs.isAvA || string.IsNullOrEmpty(qs.sid))
        {
            SetButtonVisible(false);
            return;
        }
        _qid = qs.sid;
        _setId = qs.setId ?? string.Empty;
        if (gameObject.activeInHierarchy)
        {
            StartCoroutine(FetchSweepInfoCoroutine());
        }
    }

    private void SetButtonVisible(bool show)
    {
        _visible = show;
        if (_sweepBtnGo != null)
        {
            _sweepBtnGo.SetActive(show);
        }
    }

    private void UpdateLabel()
    {
        if (_sweepLabel == null) return;
        if (_energyCost > 0)
        {
            _sweepLabel.text = string.Format("扫荡 ({0}体力)", _energyCost);
        }
        else
        {
            _sweepLabel.text = "扫荡";
        }
    }

    private IEnumerator FetchSweepInfoCoroutine()
    {
        string url = BaseUrl + "/quests/sweep-info/" + UnityWebRequest.EscapeURL(_qid) +
                     "?setId=" + UnityWebRequest.EscapeURL(_setId);
        using (UnityWebRequest req = UnityWebRequest.Get(url))
        {
            req.timeout = 5;
            yield return req.SendWebRequest();
            if (req.result != UnityWebRequest.Result.Success)
            {
                SetButtonVisible(false);
                yield break;
            }
            Hashtable root = EB.JSON.Parse(req.downloadHandler.text) as Hashtable;
            Hashtable res = (root != null) ? root["result"] as Hashtable : null;
            if (res == null)
            {
                SetButtonVisible(false);
                yield break;
            }
            bool vis = Dot.Bool("visible", res, false);
            _eligible = Dot.Bool("eligible", res, false);
            _energyCost = Dot.Integer("energyCost", res, 0);
            _energyBalance = Dot.Integer("energyBalance", res, 0);
            _minTeamPI = Dot.Integer("minTeamPI", res, 0);
            _recTeamPI = Dot.Integer("recommendedPartyPI", res, 0);
            _explorationPct = Dot.Integer("explorationPct", res, 0);

            if (!vis || _explorationPct >= 100)
            {
                SetButtonVisible(false);
                yield break;
            }
            UpdateLabel();
            SetButtonVisible(true);
        }
    }

    private int CurrentTeamPI()
    {
        if (_model == null) return 0;
        return _model.GetTeamRating();
    }

    private List<string> CurrentTeamIDs()
    {
        List<string> ids = new List<string>();
        if (_model == null || _model.Team == null || _model.Team.heroes == null) return ids;
        for (int i = 0; i < _model.Team.heroes.Count; i++)
        {
            HeroData hd = _model.Team.heroes[i];
            if (hd != null && !string.IsNullOrEmpty(hd.blueprintId))
            {
                ids.Add(hd.blueprintId);
            }
        }
        return ids;
    }

    private void OnSweepClicked()
    {
        if (_busy || _model == null || string.IsNullOrEmpty(_qid)) return;
        int teamPI = CurrentTeamPI();
        if (_minTeamPI > 0 && teamPI < _minTeamPI)
        {
            string msg = string.Format("当前小队战力 {0} 不足推荐战力的一半（至少需要 {1}），请先调整阵容或提升战力。", teamPI, _minTeamPI);
            GenericPopup.Open("无法扫荡", msg, false, new string[] { "ID_UI_COMMON_OK" }, null);
            return;
        }
        if (_energyBalance < _energyCost)
        {
            string msg = string.Format("扫荡体力不足：需要 {0} 点，当前仅剩 {1} 点（每 6 分钟恢复 1 点）。", _energyCost, _energyBalance);
            GenericPopup.Open("体力不足", msg, false, new string[] { "ID_UI_COMMON_OK" }, null);
            return;
        }
        StartCoroutine(ExecuteSweepCoroutine(teamPI));
    }

    private IEnumerator ExecuteSweepCoroutine(int teamPI)
    {
        _busy = true;
        Hashtable payload = new Hashtable();
        payload["setId"] = _setId;
        payload["teamPI"] = teamPI;
        payload["team"] = CurrentTeamIDs();
        byte[] body = Encoding.UTF8.GetBytes(EB.JSON.Stringify(payload));

        string url = BaseUrl + "/quests/sweep/" + UnityWebRequest.EscapeURL(_qid);
        using (UnityWebRequest req = new UnityWebRequest(url, "POST"))
        {
            req.uploadHandler = new UploadHandlerRaw(body);
            req.downloadHandler = new DownloadHandlerBuffer();
            req.SetRequestHeader("Content-Type", "application/json");
            req.timeout = 8;
            yield return req.SendWebRequest();
            _busy = false;

            if (req.result != UnityWebRequest.Result.Success)
            {
                GenericPopup.Open("扫荡失败", "请求本地服务失败，请稍后重试。", false, new string[] { "ID_UI_COMMON_OK" }, null);
                yield break;
            }
            Hashtable root = EB.JSON.Parse(req.downloadHandler.text) as Hashtable;
            if (root != null && root["error"] != null)
            {
                GenericPopup.Open("扫荡失败", root["error"].ToString(), false, new string[] { "ID_UI_COMMON_OK" }, null);
                Refresh();
                yield break;
            }
            Hashtable res = (root != null) ? root["result"] as Hashtable : null;
            if (res == null)
            {
                yield break;
            }

            // Apply async ResourcesManager updates (energy_pve, gold, xp, chips).
            ArrayList asyncList = (root != null) ? root["async"] as ArrayList : null;
            if (asyncList != null && Hub.Instance != null)
            {
                for (int i = 0; i < asyncList.Count; i++)
                {
                    Hashtable msg = asyncList[i] as Hashtable;
                    if (msg == null) continue;
                    string comp = Dot.String("component", msg, string.Empty);
                    if (comp == "ResourcesManager" && Hub.Instance.ResourcesManager != null)
                    {
                        Hub.Instance.ResourcesManager.OnData(msg["payload"]);
                    }
                }
            }

            int cost = Dot.Integer("energyCost", res, _energyCost);
            int bal = Dot.Integer("energyBalance", res, _energyBalance);
            int pct = Dot.Integer("explorationPct", res, _explorationPct);
            bool mastered = Dot.Bool("newlyMastered", res, false);
            string summary = string.Format("消耗体力：{0}（剩余 {1}）\n最新探索度：{2}%{3}",
                cost, bal, pct, mastered ? "\n已达成 100% 探索！" : "");

            GenericPopup.Open("扫荡完成", summary, false, new string[] { "ID_UI_COMMON_OK" }, null);
            _energyBalance = bal;
            _explorationPct = pct;
            if (mastered || pct >= 100)
            {
                SetButtonVisible(false);
            }
            else
            {
                Refresh();
            }
        }
    }
}
