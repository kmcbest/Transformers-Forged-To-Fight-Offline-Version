// Newly authored. Adds a "扫荡 (N体力)" button directly above the Begin Quest button on
// TeamSelectPresentation when the quest has been completed once and exploration < 100%.
// Calls /quests/sweep-info/<qid> and /quests/sweep/<qid> on the local Go server (port 18080).
using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using EB;
using EB.Sparx;
using UnityEngine;
using UnityEngine.Networking;

public class TftfSweepButton : MonoBehaviour
{
    private const string BaseUrl = "http://127.0.0.1:18080";

    private Component _owner;
    private Component _beginBtn;
    private ITeamSelectModel _model;
    private GameObject _sweepHolder;
    private GameObject _sweepBtnGo;
    private UILabel _sweepLabel;
    private BasicInputHandler _sweepHandler;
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

        float yOffset = 92f;
        UIWidget w = srcGo.GetComponentInChildren<UIWidget>();
        if (w != null && w.height > 20)
        {
            yOffset = w.height + 16f;
        }

        // Isolate position/anchor/press-tween animations inside an offset holder so pressing
        // the button can never snap its localPosition back onto Begin Quest.
        _sweepHolder = new GameObject("TftfSweepButtonHolder");
        _sweepHolder.layer = srcGo.layer;
        _sweepHolder.transform.parent = parent;
        _sweepHolder.transform.localPosition = new Vector3(0f, yOffset, 0f);
        _sweepHolder.transform.localRotation = Quaternion.identity;
        _sweepHolder.transform.localScale = Vector3.one;

        _sweepBtnGo = UnityEngine.Object.Instantiate(srcGo, _sweepHolder.transform);
        _sweepBtnGo.name = "TftfSweepButton";
        _sweepBtnGo.transform.localPosition = srcGo.transform.localPosition;
        _sweepBtnGo.transform.localRotation = srcGo.transform.localRotation;
        _sweepBtnGo.transform.localScale = srcGo.transform.localScale;

        // Retarget any UIRect anchors that still reference the original parent/button so NGUI
        // anchor updates stay locked to the lifted holder instead of snapping back down.
        UIRect[] rects = _sweepBtnGo.GetComponentsInChildren<UIRect>(true);
        for (int i = 0; i < rects.Length; i++)
        {
            UIRect r = rects[i];
            if (r == null) continue;
            bool changed = false;
            if (r.leftAnchor != null && r.leftAnchor.target == parent) { r.leftAnchor.target = _sweepHolder.transform; changed = true; }
            if (r.rightAnchor != null && r.rightAnchor.target == parent) { r.rightAnchor.target = _sweepHolder.transform; changed = true; }
            if (r.topAnchor != null && r.topAnchor.target == parent) { r.topAnchor.target = _sweepHolder.transform; changed = true; }
            if (r.bottomAnchor != null && r.bottomAnchor.target == parent) { r.bottomAnchor.target = _sweepHolder.transform; changed = true; }
            if (r.leftAnchor != null && r.leftAnchor.target == srcGo.transform) { r.leftAnchor.target = _sweepBtnGo.transform; changed = true; }
            if (r.rightAnchor != null && r.rightAnchor.target == srcGo.transform) { r.rightAnchor.target = _sweepBtnGo.transform; changed = true; }
            if (r.topAnchor != null && r.topAnchor.target == srcGo.transform) { r.topAnchor.target = _sweepBtnGo.transform; changed = true; }
            if (r.bottomAnchor != null && r.bottomAnchor.target == srcGo.transform) { r.bottomAnchor.target = _sweepBtnGo.transform; changed = true; }
            if (changed)
            {
                r.UpdateAnchors();
            }
        }

        _sweepLabel = _sweepBtnGo.GetComponentInChildren<UILabel>(true);
        _sweepHandler = _sweepBtnGo.GetComponent<BasicInputHandler>();
        if (_sweepHandler == null)
        {
            _sweepHandler = _sweepBtnGo.GetComponentInChildren<BasicInputHandler>(true);
        }
        _sweepUiBtn = _sweepBtnGo.GetComponentInChildren<UIButton>(true);
        if (_sweepUiBtn != null)
        {
            _sweepUiBtn.onClick.Clear();
        }
        if (_sweepHandler != null)
        {
            _sweepHandler.SetLocked(false, null, true);
            _sweepHandler.SetEnabled(true, null);
            _sweepHandler.SetOnClickEvent(delegate(GameObject go) { OnSweepClicked(); });
        }
        else if (_sweepUiBtn != null)
        {
            EventDelegate.Set(_sweepUiBtn.onClick, OnSweepClicked);
        }
        else
        {
            UIEventListener listener = UIEventListener.Get(_sweepBtnGo);
            listener.onClick = delegate(GameObject go) { OnSweepClicked(); };
        }

        _sweepHolder.SetActive(false);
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
        _setId = (qs.layout != null && !string.IsNullOrEmpty(qs.layout.setId)) ? qs.layout.setId : string.Empty;
        if (gameObject.activeInHierarchy)
        {
            StartCoroutine(FetchSweepInfoCoroutine());
        }
    }

    private void SetButtonVisible(bool show)
    {
        _visible = show;
        if (_sweepHolder != null)
        {
            _sweepHolder.SetActive(show);
        }
        else if (_sweepBtnGo != null)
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
        if (_model == null || _model.Team == null) return ids;
        for (int i = 0; i < _model.Team.size; i++)
        {
            HeroData hd = _model.Team[i];
            if (hd != null && !string.IsNullOrEmpty(hd.blueprintId))
            {
                ids.Add(hd.blueprintId);
            }
        }
        return ids;
    }

    private void OnSweepClicked()
    {
        UnityEngine.Debug.Log(string.Format("[TftfSweep] clicked qid={0} busy={1} pi={2}/{3} energy={4}/{5}",
            _qid, _busy, CurrentTeamPI(), _minTeamPI, _energyBalance, _energyCost));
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
        byte[] body = System.Text.Encoding.UTF8.GetBytes(EB.JSON.Stringify(payload));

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

            // Apply all async manager updates (ResourcesManager, BCGManager, GachaManager, etc.).
            ArrayList asyncList = (root != null) ? root["async"] as ArrayList : null;
            if (asyncList != null && Hub.Instance != null)
            {
                for (int i = 0; i < asyncList.Count; i++)
                {
                    Hashtable msg = asyncList[i] as Hashtable;
                    if (msg == null) continue;
                    string comp = Dot.String("component", msg, string.Empty);
                    string msgName = Dot.String("message", msg, "update");
                    if (string.IsNullOrEmpty(comp)) continue;
                    Manager mgr = Hub.Instance.GetManager(comp);
                    if (mgr != null)
                    {
                        mgr.Async(msgName, msg["payload"]);
                    }
                }
            }

            int bal = Dot.Integer("energyBalance", res, _energyBalance);
            int pct = Dot.Integer("explorationPct", res, _explorationPct);
            int clearedCnt = Dot.Integer("clearedCount", res, 1);
            int walkCnt = Dot.Integer("walkableCount", res, 1);
            bool mastered = Dot.Bool("newlyMastered", res, false);
            _energyBalance = bal;
            _explorationPct = pct;

            // Build native QUEST_COMPLETE action for QuestResultsScreen.
            ArrayList replayRes = res["replayResults"] as ArrayList;
            ArrayList masteryRes = res["masteryResults"] as ArrayList;
            if ((replayRes == null || replayRes.Count == 0) && (masteryRes == null || masteryRes.Count == 0))
            {
                replayRes = res["rewards"] as ArrayList;
            }
            Hashtable actPayload = new Hashtable();
            Hashtable actInner = new Hashtable();
            Hashtable qcInner = new Hashtable();
            qcInner["isFinalBoss"] = true;
            actInner["questcomplete"] = qcInner;
            actPayload["action"] = actInner;
            actPayload["visibleClearedCount"] = mastered ? walkCnt : clearedCnt;
            actPayload["walkableCount"] = walkCnt;
            actPayload["visibleWalkableCount"] = walkCnt;
            actPayload["newlyCompleted"] = false;
            actPayload["newlyMastered"] = mastered;
            actPayload["previouslyMastered"] = false;
            actPayload["replayResults"] = replayRes ?? new ArrayList();
            actPayload["masteryResults"] = masteryRes ?? new ArrayList();
            actPayload["firstResults"] = new ArrayList();

            List<Quests.Action> questActions = new List<Quests.Action>();
            questActions.Add(new Quests.Action(actPayload, null));

            // Refresh QuestsManager progression cache so returning to the quest list immediately shows 100%.
            EB.Action openResults = delegate
            {
                OpenNativeQuestResults(questActions, mastered, pct);
            };
            if (Quests.QuestsManager.Instance != null)
            {
                Quests.QuestsManager.Instance.GetQuestsProgression(delegate(string err)
                {
                    if (!string.IsNullOrEmpty(err))
                    {
                        UnityEngine.Debug.LogWarning("[TftfSweep] GetQuestsProgression err=" + err);
                    }
                    openResults();
                });
            }
            else
            {
                openResults();
            }
        }
    }

    private void OpenNativeQuestResults(List<Quests.Action> questActions, bool mastered, int pct)
    {
        if (mastered || pct >= 100)
        {
            SetButtonVisible(false);
        }

        if (WindowManager.Instance == null || _model == null || _model.QuestSummary == null)
        {
            if (!mastered && pct < 100) Refresh();
            return;
        }

        WindowManager.WindowInitInfo initInfo = new WindowManager.WindowInitInfo();
        initInfo.data = new QuestResultsScreen.Parameters
        {
            currentQuest = _model.QuestSummary,
            questActions = questActions,
            currentTeam = _model.Team
        };

        WindowManager.WindowInfo win = WindowManager.Instance.Open(FuseWindowLayer.Screen, "QuestResultsScreen", initInfo);
        if (win != null)
        {
            win.AddListenerOnce(WindowManager.WindowInfo.Event.Closed, delegate(WindowManager.WindowInfo closingInfo)
            {
                if (this == null) return;
                if (mastered || pct >= 100)
                {
                    SetButtonVisible(false);
                }
                else
                {
                    Refresh();
                }
            });
        }
        else if (!mastered && pct < 100)
        {
            Refresh();
        }
    }
}
