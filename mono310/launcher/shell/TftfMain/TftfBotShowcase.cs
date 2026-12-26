// Newly authored. Bot Moveset Showcase mode inside CharacterDetailScreen (see docs/BOT_SHOWCASE_DESIGN.md).
// Loads the full combat prefab (eASSET_TYPE.Character) via TFormAssetManager with zero AssetBundle patching,
// drives Animator + MoveSequencer (ShowcaseMode) + PropsController + CharacterAudio, and provides compact
// NGUI melee/ranged/special/combo/slow-mo/reset controls. Compiled into Assembly-CSharp.
using System;
using System.Collections;
using System.Collections.Generic;
using EB.MoveEditor;
using UnityEngine;

public class TftfBotShowcase : MonoBehaviour
{
    private static float _globalSpeedScale = 1f;
    public static float GlobalSpeedScale { get { return _globalSpeedScale; } private set { _globalSpeedScale = value; } }

    private static readonly Quaternion StandardRightRotation = Quaternion.Euler(0f, 90f, 0f);
    private static readonly int HashIdle = Animator.StringToHash("Idle");
    private static readonly int HashHeavy = Animator.StringToHash("HeavyAttack");
    private static readonly int[] HashLight = new int[4]
    {
        Animator.StringToHash("LightAttack01"),
        Animator.StringToHash("LightAttack02"),
        Animator.StringToHash("LightAttack03"),
        Animator.StringToHash("LightAttack04")
    };
    private static readonly int[] HashMedium = new int[2]
    {
        Animator.StringToHash("MediumAttack01"),
        Animator.StringToHash("MediumAttack02")
    };
    private static readonly int[] HashRanged = new int[3]
    {
        Animator.StringToHash("RangedAttack01"),
        Animator.StringToHash("RangedAttack02"),
        Animator.StringToHash("RangedAttack03")
    };
    private static readonly int[] HashSpecial = new int[2]
    {
        Animator.StringToHash("SpecialAttack01"),
        Animator.StringToHash("SpecialAttack02")
    };

    private const float NormalCamZoomFactor = 1.25f;
    private const float WideCamZoomFactor = 1.50f;
    private const float NormalCamRightShiftRatio = 0.06f;
    private const float WideCamRightShiftRatio = 0.09f;
    private const float CamTweenDuration = 0.25f;
    private const float FaceRightDuration = 0.12f;
    private const float ReturnPosDuration = 0.22f;

    private static readonly float[] SpeedSteps = new float[3] { 1f, 0.5f, 0.2f };

    private struct SavedGoState
    {
        public GameObject Go;
        public bool WasActive;
    }

    private struct ButtonSlot
    {
        public string Key;
        public UIWidget Bg;
        public UILabel Label;
        public bool Accent;
    }

    private CharacterDetailScreen _screen;
    private HeroData _heroData;
    private CharacterWorldLoader _actorLoader;
    private GameObject _lwCharacter;
    private GameObject _loadingSpinner;

    private bool _active;
    private bool _isLoadingFightModel;
    private int _loadToken;
    private string _loadedModelId;
    private GameObject _fightGo;
    private Animator _fightAnimator;
    private MoveSequencer _fightSequencer;
    private PropsController _fightProps;

    private Vector3 _spawnPos;
    private Vector3 _baseCamPos;
    private bool _hasBaseCamPos;

    private Coroutine _moveRoutine;
    private Coroutine _camRoutine;
    private Coroutine _rotRoutine;
    private Coroutine _posRoutine;
    private bool _userDraggedDuringMove;
    private int _speedIndex;
    private bool _paused;
    private string _activeButtonKey;

    private float EffectiveSpeed { get { return _paused ? 0f : SpeedSteps[_speedIndex]; } }

    private readonly List<SavedGoState> _hiddenPanels = new List<SavedGoState>();
    private readonly List<ButtonSlot> _buttons = new List<ButtonSlot>();

    private GameObject _uiRoot;
    private GameObject _entryButtonGo;
    private UILabel _entryButtonLabel;
    private GameObject _controlsRoot;
    private GameObject _leftColumn;
    private GameObject _rightColumn;
    private UILabel _speedButtonLabel;
    private UILabel _pauseButtonLabel;
    private UILabel _dummyButtonLabel;
    private GameObject _sp3ExitButtonGo;
    private UIAtlas _btnAtlas;

    // SP3 Showcase preview state
    private static readonly string[] Sp3DummyModelIds = new string[] { "bumblebee_gs_kabam", "grimlock_gs_mp08" };
    private static readonly string[] Sp3DummyNamesZh = new string[] { "木桩:蜂", "木桩:钢" };
    private static readonly string[] Sp3DummyNamesEn = new string[] { "VS:BEE", "VS:GRIM" };
    private int _sp3DummyIndex;
    private bool _sp3Playing;
    private Coroutine _sp3Routine;
    private TFormMatineeStage _sp3Stage;
    private GameObject _sp3DummyGo;
    private string _sp3DummyLoadedId;
    private Camera _sp3PrevCam;
    private bool _sp3PrevCamWasEnabled;
    private string _btnSpriteName;
    private UIBasicSprite.Type _btnSpriteType = UIBasicSprite.Type.Sliced;
    private Texture2D _solidTex;
    private bool _uiBuilt;
    private int _lastScreenW;
    private int _lastScreenH;

    // -------------------------------------------------------------------------
    // Static hooks invoked by CharacterDetailScreen (injected via compat310.py)
    // -------------------------------------------------------------------------

    public static TftfBotShowcase GetOrAttach(CharacterDetailScreen screen)
    {
        if (screen == null) return null;
        TftfBotShowcase comp = screen.GetComponent<TftfBotShowcase>();
        if (comp == null) comp = screen.gameObject.AddComponent<TftfBotShowcase>();
        comp._screen = screen;
        return comp;
    }

    public static bool IsActiveFor(CharacterDetailScreen screen)
    {
        if (screen == null) return false;
        TftfBotShowcase comp = screen.GetComponent<TftfBotShowcase>();
        return comp != null && comp._active;
    }

    public static bool IsRotationLocked(CharacterDetailScreen screen)
    {
        return IsActiveFor(screen);
    }

    public static void OnWindowEnter(CharacterDetailScreen screen, HeroData heroData, CharacterWorldLoader actorLoader, GameObject loadingSpinner)
    {
        TftfBotShowcase comp = GetOrAttach(screen);
        if (comp == null) return;
        comp.HandleWindowEnter(heroData, actorLoader, loadingSpinner);
    }

    public static void OnCharacterSwitching(CharacterDetailScreen screen)
    {
        if (screen == null) return;
        TftfBotShowcase comp = screen.GetComponent<TftfBotShowcase>();
        if (comp != null) comp.HandleCharacterSwitching();
    }

    public static void OnCharacterLoaded(CharacterDetailScreen screen, HeroData heroData, CharacterWorldLoader actorLoader, GameObject lwCharacter, GameObject loadingSpinner, Vector3 baseCamPos)
    {
        TftfBotShowcase comp = GetOrAttach(screen);
        if (comp == null) return;
        comp.HandleCharacterLoaded(heroData, actorLoader, lwCharacter, loadingSpinner, baseCamPos);
    }

    public static bool HandleBack(CharacterDetailScreen screen)
    {
        if (screen == null) return false;
        TftfBotShowcase comp = screen.GetComponent<TftfBotShowcase>();
        if (comp != null && comp._active)
        {
            if (comp._sp3Playing)
            {
                comp.StopSp3Preview();
                return true;
            }
            comp.ExitShowcase(restoreCamera: true);
            return true;
        }
        return false;
    }

    public static bool HandleDragRotate(CharacterDetailScreen screen, Vector2 delta, float speedFactor)
    {
        if (screen == null) return false;
        TftfBotShowcase comp = screen.GetComponent<TftfBotShowcase>();
        if (comp == null || !comp._active) return false;
        comp.DragRotateFightModel(delta, speedFactor);
        return true;
    }

    public static void Cleanup(CharacterDetailScreen screen)
    {
        if (screen == null) return;
        TftfBotShowcase comp = screen.GetComponent<TftfBotShowcase>();
        if (comp != null) comp.FullCleanup();
    }

    // -------------------------------------------------------------------------
    // Unity lifecycle
    // -------------------------------------------------------------------------

    private void Update()
    {
        if (!_uiBuilt)
        {
            TryBuildUI();
        }
        if (_uiBuilt && (Screen.width != _lastScreenW || Screen.height != _lastScreenH))
        {
            PlaceUI();
        }
    }

    private void LateUpdate()
    {
        if (!_active) return;

        // Clamp RootMotion travel so heavy/SP dashes stay comfortably inside frame.
        if (_fightGo != null && _fightAnimator != null && _fightAnimator.applyRootMotion)
        {
            Vector3 p = _fightGo.transform.position;
            Vector3 horiz = new Vector3(p.x - _spawnPos.x, 0f, p.z - _spawnPos.z);
            const float maxHoriz = 11f;
            if (horiz.sqrMagnitude > maxHoriz * maxHoriz)
            {
                horiz = horiz.normalized * maxHoriz;
                p.x = _spawnPos.x + horiz.x;
                p.z = _spawnPos.z + horiz.z;
            }
            if (p.y < _spawnPos.y - 1.5f) p.y = _spawnPos.y - 1.5f;
            if (p.y > _spawnPos.y + 8.0f) p.y = _spawnPos.y + 8.0f;
            _fightGo.transform.position = p;
        }

        if (_fightSequencer == null) return;
        if (MoveManager.IsInitialized() && MoveManager.Instance.UpdateMode != MoveManager.RuntimeUpdateMode.Automatic)
        {
            float dt = UnityEngine.Time.deltaTime;
            if (dt > 0f)
            {
                _fightSequencer.UpdateTime(dt);
                _fightSequencer.UpdateEvents();
            }
        }
    }

    private void OnDestroy()
    {
        FullCleanup();
        if (_uiRoot != null)
        {
            Destroy(_uiRoot);
            _uiRoot = null;
        }
        if (_solidTex != null)
        {
            Destroy(_solidTex);
            _solidTex = null;
        }
    }

    // -------------------------------------------------------------------------
    // Screen integration handlers
    // -------------------------------------------------------------------------

    private void HandleWindowEnter(HeroData heroData, CharacterWorldLoader actorLoader, GameObject loadingSpinner)
    {
        _heroData = heroData;
        if (actorLoader != null) _actorLoader = actorLoader;
        if (loadingSpinner != null) _loadingSpinner = loadingSpinner;

        bool isBot = _heroData != null && !_heroData.IsTower();
        if (!isBot && _active)
        {
            ExitShowcase(restoreCamera: false);
        }

        if (!_uiBuilt) TryBuildUI();

        if (_active && isBot)
        {
            // WindowEnter re-enabled some panels for the newly switched hero; re-capture and hide them cleanly.
            _hiddenPanels.Clear();
            HideOriginalPanels();
        }

        RefreshUIVisibility();
    }

    private void HandleCharacterSwitching()
    {
        if (!_active) return;
        StopActiveMoveAndCoroutines();
        ReleaseFightModel();
        _lwCharacter = null;
    }

    private void HandleCharacterLoaded(HeroData heroData, CharacterWorldLoader actorLoader, GameObject lwCharacter, GameObject loadingSpinner, Vector3 baseCamPos)
    {
        _heroData = heroData;
        if (actorLoader != null) _actorLoader = actorLoader;
        _lwCharacter = lwCharacter;
        if (loadingSpinner != null) _loadingSpinner = loadingSpinner;
        _baseCamPos = baseCamPos;
        _hasBaseCamPos = true;

        if (!_uiBuilt) TryBuildUI();
        RefreshUIVisibility();

        if (_active && _heroData != null && !_heroData.IsTower())
        {
            LoadFightModelForCurrentHero();
        }
    }

    // -------------------------------------------------------------------------
    // Enter / Exit Showcase Mode
    // -------------------------------------------------------------------------

    private void EnterShowcase()
    {
        if (_active) return;
        if (_heroData == null || _heroData.IsTower()) return;
        if (_actorLoader == null || _actorLoader.world == null) return;

        _active = true;
        _speedIndex = 0;
        _paused = false;
        GlobalSpeedScale = 1f;
        _activeButtonKey = null;
        UpdateSpeedLabel();
        UpdatePauseLabel();

        if (_screen != null)
        {
            _screen.StopCoroutine("AutoRotateCharacter");
        }

        _hiddenPanels.Clear();
        HideOriginalPanels();
        RefreshUIVisibility();
        UpdateSpeedLabel();
        HighlightButton(null);

        LoadFightModelForCurrentHero();
    }

    private void ExitShowcase(bool restoreCamera)
    {
        if (!_active) return;
        StopSp3Preview();
        _active = false;
        _loadToken++;
        _isLoadingFightModel = false;
        _speedIndex = 0;
        _paused = false;
        GlobalSpeedScale = 1f;
        _activeButtonKey = null;

        StopActiveMoveAndCoroutines();
        ReleaseFightModel();

        if (_loadingSpinner != null)
        {
            _loadingSpinner.SetActive(false);
        }
        if (_lwCharacter != null)
        {
            _lwCharacter.SetActive(true);
        }

        RestoreOriginalPanels();
        RefreshUIVisibility();

        if (restoreCamera && _hasBaseCamPos && _actorLoader != null && _actorLoader.relPosition != null)
        {
            StartCameraTween(_baseCamPos);
        }

        if (_screen != null && _lwCharacter != null && _screen.isActiveAndEnabled)
        {
            _screen.StopCoroutine("AutoRotateCharacter");
            _screen.StartCoroutine("AutoRotateCharacter");
        }
    }

    private void FullCleanup()
    {
        StopSp3Preview();
        _loadToken++;
        _isLoadingFightModel = false;
        GlobalSpeedScale = 1f;
        StopActiveMoveAndCoroutines();
        ReleaseFightModel();
        if (_active)
        {
            _active = false;
            RestoreOriginalPanels();
            RefreshUIVisibility();
        }
        _lwCharacter = null;
    }

    // -------------------------------------------------------------------------
    // Fight Model Loading & Teardown
    // -------------------------------------------------------------------------

    private void LoadFightModelForCurrentHero()
    {
        if (_heroData == null || _heroData.blueprint == null || _actorLoader == null || _actorLoader.world == null)
        {
            return;
        }

        StopActiveMoveAndCoroutines();
        ReleaseFightModel();

        if (!MoveManager.IsInitialized())
        {
            MoveManager.InitializeInstance();
        }

        if (_lwCharacter != null)
        {
            _spawnPos = _lwCharacter.transform.position;
            _lwCharacter.SetActive(false);
        }
        else
        {
            _spawnPos = _actorLoader.world.transform.position;
        }

        if (_loadingSpinner != null)
        {
            _loadingSpinner.SetActive(true);
        }

        string modelId = _heroData.blueprint.ModelID;
        int token = ++_loadToken;
        _isLoadingFightModel = true;

        TFormAssetManager.Instance.LoadAndUse(
            modelId,
            TFormAssetManager.eASSET_TYPE.Character,
            _spawnPos,
            StandardRightRotation,
            _actorLoader.world.transform,
            delegate (GameObject go)
            {
                OnFightModelLoaded(token, modelId, go);
            });
    }

    private void OnFightModelLoaded(int token, string modelId, GameObject go)
    {
        if (token != _loadToken || !_active || _actorLoader == null || _actorLoader.world == null)
        {
            if (go != null && TFormAssetManager.Instance != null)
            {
                TFormAssetManager.Instance.Unuse(modelId, go, TFormAssetManager.eASSET_TYPE.Character);
            }
            return;
        }

        _isLoadingFightModel = false;
        if (_loadingSpinner != null)
        {
            _loadingSpinner.SetActive(false);
        }

        if (go == null)
        {
            EB.Debug.LogWarning("[TftfBotShowcase] Failed to load fight model: " + modelId);
            if (_lwCharacter != null) _lwCharacter.SetActive(true);
            return;
        }

        _fightGo = go;
        _loadedModelId = modelId;

        go.transform.SetParent(_actorLoader.world.transform, true);
        go.transform.position = _spawnPos;
        go.transform.rotation = StandardRightRotation;
        go.transform.localScale = (_lwCharacter != null) ? _lwCharacter.transform.localScale : Vector3.one;
        go.SetActive(true);

        // Disable combat controllers/hitboxes so nothing calls BattleArbiter in frontend.
        PlayerController pc = go.GetComponent<PlayerController>();
        if (pc != null) pc.enabled = false;
        CharacterDamage dmg = go.GetComponent<CharacterDamage>();
        if (dmg != null) dmg.enabled = false;
        Collider[] colliders = go.GetComponentsInChildren<Collider>(true);
        for (int i = 0; i < colliders.Length; i++)
        {
            if (colliders[i] != null) colliders[i].enabled = false;
        }

        PrefabLib prefabLib = go.GetComponent<PrefabLib>();
        if (prefabLib != null)
        {
            prefabLib.RegisterAll(string.Empty);
        }

        MoveSet moveSet = go.GetComponent<MoveSet>();
        if (moveSet != null)
        {
            moveSet.LoadMoves();
        }

        if (TftfRuntimeKitbash.HasConfig(modelId))
        {
            StartCoroutine(ApplyKitbashAndFinishShowcaseLoad(token, modelId, go));
            return;
        }

        FinishFightModelSetup(go);
    }

    private IEnumerator ApplyKitbashAndFinishShowcaseLoad(int token, string modelId, GameObject go)
    {
        yield return StartCoroutine(TftfRuntimeKitbash.ApplyCoroutine(go, modelId));
        if (token != _loadToken || !_active || go == null || go != _fightGo) yield break;
        FinishFightModelSetup(go);
    }

    private void FinishFightModelSetup(GameObject go)
    {
        _fightProps = go.GetComponent<PropsController>();
        if (_fightProps != null)
        {
            _fightProps.Reset(PropInitFlags.Gameplay);
        }

        _fightAnimator = go.GetComponent<Animator>();
        if (_fightAnimator == null)
        {
            _fightAnimator = go.GetComponentInChildren<Animator>();
        }
        if (_fightAnimator != null)
        {
            _fightAnimator.applyRootMotion = false;
            _fightAnimator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
        }

        _fightSequencer = go.GetComponent<MoveSequencer>();
        if (_fightSequencer != null)
        {
            _fightSequencer.ShowcaseMode = true;
            _fightSequencer.Flipped = false;
            _fightSequencer.Opponent = null;
            _fightSequencer.Init(_fightAnimator, SequencerMode.Runtime, PreAllocationOptions.Normal);
        }

        ApplyPlaybackSpeed(EffectiveSpeed);
        PlayIdleSafe(0f);

        if (_hasBaseCamPos)
        {
            StartCameraTween(GetShowcaseCameraPos(NormalCamZoomFactor, NormalCamRightShiftRatio));
        }
    }

    private void ReleaseFightModel()
    {
        if (_fightSequencer != null)
        {
            _fightSequencer.StopAll();
            _fightSequencer.ShowcaseMode = false;
            _fightSequencer = null;
        }
        if (_fightProps != null)
        {
            _fightProps.HideAll(this);
            _fightProps = null;
        }
        _fightAnimator = null;

        if (_fightGo != null)
        {
            if (!string.IsNullOrEmpty(_loadedModelId) && TFormAssetManager.Instance != null)
            {
                TFormAssetManager.Instance.Unuse(_loadedModelId, _fightGo, TFormAssetManager.eASSET_TYPE.Character);
            }
            else
            {
                Destroy(_fightGo);
            }
            _fightGo = null;
            _loadedModelId = null;
        }
    }

    // -------------------------------------------------------------------------
    // Move Playback, Combo Queue, Camera & Facing
    // -------------------------------------------------------------------------

    private void PlaySingleMove(string buttonKey, int stateHash, bool isWideMove)
    {
        PlaySequence(buttonKey, new int[1] { stateHash }, 0.96f, isWideMove);
    }

    private void PlayFiveHitCombo()
    {
        int[] seq = new int[5]
        {
            HashMedium[0],
            HashLight[0],
            HashLight[1],
            HashLight[2],
            HashMedium[1]
        };
        PlaySequence("combo", seq, 0.78f, isWideMove: false);
    }

    private void PlayRangedBurst()
    {
        PlaySequence("r3", HashRanged, 0.80f, isWideMove: false);
    }

    private void PlaySequence(string buttonKey, int[] stateHashes, float chainThreshold, bool isWideMove)
    {
        if (!_active || _fightGo == null || _fightAnimator == null || stateHashes == null || stateHashes.Length == 0)
        {
            return;
        }

        // If user clicks a move while paused, automatically resume so the move visibly plays.
        if (_paused)
        {
            _paused = false;
            ApplyPlaybackSpeed(EffectiveSpeed);
            UpdatePauseLabel();
        }

        StopMoveRoutineOnly();
        ResetActiveEffects();

        _activeButtonKey = buttonKey;
        HighlightButton(buttonKey);
        _userDraggedDuringMove = false;

        if (isWideMove)
        {
            StartFacingTween(StandardRightRotation, FaceRightDuration);
            if (_hasBaseCamPos)
            {
                StartCameraTween(GetShowcaseCameraPos(WideCamZoomFactor, WideCamRightShiftRatio));
            }
        }
        else if (_hasBaseCamPos)
        {
            StartCameraTween(GetShowcaseCameraPos(NormalCamZoomFactor, NormalCamRightShiftRatio));
        }

        _moveRoutine = StartCoroutine(RunMoveSequence(stateHashes, chainThreshold, isWideMove));
    }

    private IEnumerator RunMoveSequence(int[] stateHashes, float chainThreshold, bool isWideMove)
    {
        if (_fightAnimator != null)
        {
            // Keep AttackWindow=true during attack playback so animator_char_fight
            // does not immediately exit SpecialAttack01/02 back to Idle after 1-2 frames.
            _fightAnimator.SetBool(PlayerController.AttackWindowAnimatorFlag, true);
            // Enable RootMotion for heavy & special attacks so flying/dashing heavy moves travel naturally.
            _fightAnimator.applyRootMotion = isWideMove;
        }

        for (int i = 0; i < stateHashes.Length; i++)
        {
            if (_fightAnimator == null || _fightGo == null) yield break;

            int hash = stateHashes[i];
            if (!_fightAnimator.HasState(0, hash))
            {
                continue;
            }

            bool isLast = (i == stateHashes.Length - 1);
            float waitTarget = isLast ? 0.96f : chainThreshold;

            if (i == 0)
            {
                _fightAnimator.Play(hash, 0, 0f);
            }
            else
            {
                _fightAnimator.CrossFade(hash, 0.08f, 0, 0f);
            }

            // Wait one frame so Animator enters/transitions into the target state.
            yield return null;

            float elapsed = 0f;
            float maxWait = isWideMove ? 8.0f : 5.0f;
            while (_fightAnimator != null && _fightGo != null && elapsed < maxWait)
            {
                AnimatorStateInfo cur = _fightAnimator.GetCurrentAnimatorStateInfo(0);
                bool inTarget = (cur.shortNameHash == hash);
                bool transitioningToTarget = _fightAnimator.IsInTransition(0) &&
                    _fightAnimator.GetNextAnimatorStateInfo(0).shortNameHash == hash;

                if (inTarget && cur.normalizedTime >= waitTarget)
                {
                    break;
                }
                if (!inTarget && !transitioningToTarget && elapsed > 0.35f)
                {
                    // State already transitioned back to Idle on its own.
                    break;
                }

                float speed = EffectiveSpeed;
                if (speed > 0f)
                {
                    elapsed += UnityEngine.Time.deltaTime * speed;
                }
                yield return null;
            }
        }

        // Return cleanly to Idle and restore origin/normal camera.
        if (_fightAnimator != null)
        {
            _fightAnimator.SetBool(PlayerController.AttackWindowAnimatorFlag, false);
            _fightAnimator.applyRootMotion = false;
        }
        ResetActiveEffects();
        PlayIdleSafe(0.12f);
        StartPositionTween(_spawnPos, ReturnPosDuration);

        if (isWideMove && _hasBaseCamPos)
        {
            StartCameraTween(GetShowcaseCameraPos(NormalCamZoomFactor, NormalCamRightShiftRatio));
        }

        _activeButtonKey = null;
        HighlightButton(null);
        _moveRoutine = null;
    }

    private void ResetActiveEffects()
    {
        if (_fightAnimator != null)
        {
            _fightAnimator.SetBool(PlayerController.AttackWindowAnimatorFlag, false);
            _fightAnimator.applyRootMotion = false;
        }
        if (_fightSequencer != null)
        {
            _fightSequencer.StopAll();
        }
        if (_fightProps != null)
        {
            _fightProps.HideAll(this);
            _fightProps.Reset(PropInitFlags.Gameplay);
        }
    }

    private void PlayIdleSafe(float crossFadeDuration)
    {
        if (_fightAnimator == null) return;
        if (!_fightAnimator.HasState(0, HashIdle)) return;
        if (crossFadeDuration > 0f)
        {
            _fightAnimator.CrossFade(HashIdle, crossFadeDuration, 0, 0f);
        }
        else
        {
            _fightAnimator.Play(HashIdle, 0, 0f);
        }
    }

    private void CycleSpeed()
    {
        _speedIndex = (_speedIndex + 1) % SpeedSteps.Length;
        ApplyPlaybackSpeed(EffectiveSpeed);
        UpdateSpeedLabel();
    }

    private void TogglePause()
    {
        _paused = !_paused;
        ApplyPlaybackSpeed(EffectiveSpeed);
        UpdatePauseLabel();
    }

    private void ApplyPlaybackSpeed(float speed)
    {
        GlobalSpeedScale = speed;
        if (_fightAnimator != null)
        {
            _fightAnimator.speed = speed;
        }
        if (_fightSequencer != null)
        {
            _fightSequencer.SetSpeed(speed);
        }
        if (_fightProps != null)
        {
            _fightProps.SetAnimatorSpeed(speed);
        }
        if (_fightGo != null)
        {
            ParticleSystem[] particles = _fightGo.GetComponentsInChildren<ParticleSystem>(true);
            for (int i = 0; i < particles.Length; i++)
            {
                if (particles[i] == null) continue;
                ParticleSystem.MainModule main = particles[i].main;
                main.simulationSpeed = speed;
            }
        }
    }

    private void ResetView()
    {
        _userDraggedDuringMove = false;
        if (_fightGo != null)
        {
            StartFacingTween(StandardRightRotation, 0.2f);
            StartPositionTween(_spawnPos, 0.2f);
        }
        if (_hasBaseCamPos)
        {
            StartCameraTween(GetShowcaseCameraPos(NormalCamZoomFactor, NormalCamRightShiftRatio));
        }
    }

    private void DragRotateFightModel(Vector2 delta, float speedFactor)
    {
        if (_fightGo == null) return;
        _userDraggedDuringMove = true;
        if (_rotRoutine != null)
        {
            StopCoroutine(_rotRoutine);
            _rotRoutine = null;
        }
        _fightGo.transform.RotateAround(_fightGo.transform.position, Vector3.up, (0f - delta.x) * speedFactor);
    }

    private Vector3 GetShowcaseCameraPos(float zoomFactor, float rightShiftRatio)
    {
        Vector3 pos = _baseCamPos;
        pos.z = _baseCamPos.z * zoomFactor;
        pos.x = _baseCamPos.x + Mathf.Abs(_baseCamPos.z) * rightShiftRatio;
        return pos;
    }

    private void StartCameraTween(Vector3 targetPos)
    {
        if (_actorLoader == null || _actorLoader.relPosition == null) return;
        if (_camRoutine != null) StopCoroutine(_camRoutine);
        _camRoutine = StartCoroutine(TweenTransformPos(_actorLoader.relPosition.transform, targetPos, CamTweenDuration, delegate { _camRoutine = null; }));
    }

    private void StartFacingTween(Quaternion targetRot, float duration)
    {
        if (_fightGo == null) return;
        if (_rotRoutine != null) StopCoroutine(_rotRoutine);
        _rotRoutine = StartCoroutine(TweenFightRotation(targetRot, duration));
    }

    private void StartPositionTween(Vector3 targetPos, float duration)
    {
        if (_fightGo == null) return;
        if (_posRoutine != null) StopCoroutine(_posRoutine);
        _posRoutine = StartCoroutine(TweenTransformPos(_fightGo.transform, targetPos, duration, delegate { _posRoutine = null; }));
    }

    private IEnumerator TweenTransformPos(Transform target, Vector3 endPos, float duration, System.Action onDone)
    {
        if (target == null)
        {
            if (onDone != null) onDone();
            yield break;
        }
        Vector3 startPos = target.position;
        float t = 0f;
        while (t < duration && target != null)
        {
            t += UnityEngine.Time.deltaTime;
            float u = Mathf.Clamp01(t / Mathf.Max(0.001f, duration));
            float smooth = u * u * (3f - 2f * u);
            target.position = Vector3.Lerp(startPos, endPos, smooth);
            yield return null;
        }
        if (target != null) target.position = endPos;
        if (onDone != null) onDone();
    }

    private IEnumerator TweenFightRotation(Quaternion endRot, float duration)
    {
        if (_fightGo == null)
        {
            _rotRoutine = null;
            yield break;
        }
        Quaternion startRot = _fightGo.transform.rotation;
        float t = 0f;
        while (t < duration && _fightGo != null && !_userDraggedDuringMove)
        {
            t += UnityEngine.Time.deltaTime;
            float u = Mathf.Clamp01(t / Mathf.Max(0.001f, duration));
            float smooth = u * u * (3f - 2f * u);
            _fightGo.transform.rotation = Quaternion.Slerp(startRot, endRot, smooth);
            yield return null;
        }
        if (_fightGo != null && !_userDraggedDuringMove)
        {
            _fightGo.transform.rotation = endRot;
        }
        _rotRoutine = null;
    }

    private void StopMoveRoutineOnly()
    {
        if (_moveRoutine != null)
        {
            StopCoroutine(_moveRoutine);
            _moveRoutine = null;
        }
    }

    private void StopActiveMoveAndCoroutines()
    {
        StopMoveRoutineOnly();
        if (_camRoutine != null) { StopCoroutine(_camRoutine); _camRoutine = null; }
        if (_rotRoutine != null) { StopCoroutine(_rotRoutine); _rotRoutine = null; }
        if (_posRoutine != null) { StopCoroutine(_posRoutine); _posRoutine = null; }
    }

    // -------------------------------------------------------------------------
    // Original Screen Panel Hide / Restore
    // -------------------------------------------------------------------------

    private void HideOriginalPanels()
    {
        if (_screen == null) return;

        Transform root = _screen.transform;
        for (int i = 0; i < root.childCount; i++)
        {
            Transform child = root.GetChild(i);
            if (child == null) continue;
            if (_uiRoot != null && (child == _uiRoot.transform || child.IsChildOf(_uiRoot.transform))) continue;
            if (ShouldKeepNodeVisible(child)) continue;

            // If this container holds a protected node (e.g. Back button, << / >> arrows, rotator, spinner),
            // recurse one level down so we only hide sibling info panels.
            if (ContainsProtectedNode(child))
            {
                HideNonProtectedChildren(child);
            }
            else
            {
                RecordAndHide(child.gameObject);
            }
        }
    }

    private void HideNonProtectedChildren(Transform parent)
    {
        for (int i = 0; i < parent.childCount; i++)
        {
            Transform child = parent.GetChild(i);
            if (child == null) continue;
            if (_uiRoot != null && (child == _uiRoot.transform || child.IsChildOf(_uiRoot.transform))) continue;
            if (ShouldKeepNodeVisible(child)) continue;

            if (ContainsProtectedNode(child))
            {
                HideNonProtectedChildren(child);
            }
            else
            {
                RecordAndHide(child.gameObject);
            }
        }
    }

    private bool ShouldKeepNodeVisible(Transform t)
    {
        string n = t.name;
        if (string.IsNullOrEmpty(n)) return false;
        string low = n.ToLowerInvariant();
        return low.Contains("rotator")
            || low.Contains("spinner")
            || low.Contains("loading")
            || low.Contains("nextcharacter")
            || low.Contains("prevcharacter")
            || low.Contains("previouscharacter")
            || low.Contains("next_button")
            || low.Contains("prev_button");
    }

    private bool ContainsProtectedNode(Transform parent)
    {
        for (int i = 0; i < parent.childCount; i++)
        {
            Transform child = parent.GetChild(i);
            if (child == null) continue;
            if (_uiRoot != null && (child == _uiRoot.transform || child.IsChildOf(_uiRoot.transform))) return true;
            if (ShouldKeepNodeVisible(child) || ContainsProtectedNode(child)) return true;
        }
        return false;
    }

    private void RecordAndHide(GameObject go)
    {
        if (go == null) return;
        _hiddenPanels.Add(new SavedGoState { Go = go, WasActive = go.activeSelf });
        if (go.activeSelf) go.SetActive(false);
    }

    private void RestoreOriginalPanels()
    {
        for (int i = _hiddenPanels.Count - 1; i >= 0; i--)
        {
            SavedGoState st = _hiddenPanels[i];
            if (st.Go != null)
            {
                st.Go.SetActive(st.WasActive);
            }
        }
        _hiddenPanels.Clear();
    }

    // -------------------------------------------------------------------------
    // Native NGUI Construction & Layout
    // -------------------------------------------------------------------------

    private bool IsChineseUI()
    {
        try
        {
            UILabel[] labels = GetComponentsInChildren<UILabel>(true);
            for (int i = 0; i < labels.Length; i++)
            {
                string txt = labels[i] != null ? labels[i].text : null;
                if (string.IsNullOrEmpty(txt)) continue;
                for (int c = 0; c < txt.Length; c++)
                {
                    if (txt[c] >= '\u4e00' && txt[c] <= '\u9fff') return true;
                }
            }
        }
        catch { }
        return Application.systemLanguage == SystemLanguage.Chinese
            || Application.systemLanguage == SystemLanguage.ChineseSimplified
            || Application.systemLanguage == SystemLanguage.ChineseTraditional;
    }

    private Font FindScreenFont()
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

    private void FindButtonSpriteTemplate()
    {
        if (_btnAtlas != null) return;
        UISprite[] sprites = GetComponentsInChildren<UISprite>(true);
        UISprite best = null;
        int bestScore = -1;
        for (int i = 0; i < sprites.Length; i++)
        {
            UISprite s = sprites[i];
            if (s == null || s.atlas == null || string.IsNullOrEmpty(s.spriteName)) continue;
            string sn = s.spriteName.ToLowerInvariant();
            string gn = s.gameObject.name.ToLowerInvariant();
            string pn = (s.transform.parent != null) ? s.transform.parent.name.ToLowerInvariant() : string.Empty;
            int score = -1;
            if (sn.Contains("btn") && (sn.Contains("green") || sn.Contains("1st") || sn.Contains("pri") || sn.Contains("cta"))) score = 100;
            else if ((gn.Contains("forge") || pn.Contains("forge") || gn.Contains("upgrade") || pn.Contains("upgrade")) && (sn.Contains("btn") || sn.Contains("button"))) score = 95;
            else if (sn.Contains("btn") || sn.Contains("button")) score = 80;
            else if (s.type == UIBasicSprite.Type.Sliced && (sn.Contains("frame") || sn.Contains("bg") || sn.Contains("box") || sn.Contains("panel"))) score = 40;
            if (score > bestScore)
            {
                bestScore = score;
                best = s;
            }
        }
        if (best != null)
        {
            _btnAtlas = best.atlas;
            _btnSpriteName = best.spriteName;
            _btnSpriteType = best.type;
        }
    }

    private bool TryBuildUI()
    {
        Font font = FindScreenFont();
        if (font == null) return false;

        FindButtonSpriteTemplate();

        int maxDepth = 0;
        UIPanel[] panels = GetComponentsInChildren<UIPanel>(true);
        for (int i = 0; i < panels.Length; i++)
        {
            if (panels[i] != null && panels[i].depth > maxDepth) maxDepth = panels[i].depth;
        }

        _solidTex = new Texture2D(1, 1, TextureFormat.RGBA32, false);
        _solidTex.SetPixel(0, 0, Color.white);
        _solidTex.Apply();

        _uiRoot = NGUITools.AddChild(gameObject);
        _uiRoot.name = "TftfBotShowcaseUI";
        _uiRoot.layer = gameObject.layer;
        UIPanel uiPanel = _uiRoot.AddComponent<UIPanel>();
        uiPanel.depth = maxDepth + 40;

        bool zh = IsChineseUI();

        // 1. Entry button at bottom-right (below Special Moves list)
        _entryButtonGo = CreateButton(
            _uiRoot,
            "entry",
            zh ? "技能展示" : "SHOWCASE",
            font,
            188,
            56,
            24,
            true,
            delegate { EnterShowcase(); },
            out _entryButtonLabel);

        // 2. Showcase mode left & right action bars
        _controlsRoot = NGUITools.AddChild(_uiRoot);
        _controlsRoot.name = "ShowcaseControls";
        _controlsRoot.layer = gameObject.layer;

        _leftColumn = NGUITools.AddChild(_controlsRoot);
        _leftColumn.name = "LeftMeleeBar";
        _leftColumn.layer = gameObject.layer;

        _rightColumn = NGUITools.AddChild(_controlsRoot);
        _rightColumn.name = "RightSpecialBar";
        _rightColumn.layer = gameObject.layer;

        _buttons.Clear();

        // Left column: 五连, L1, L2, L3, L4, M1, M2, 重击
        AddColumnButton(_leftColumn, 0, "combo", zh ? "五连" : "COMBO", font, true, delegate { PlayFiveHitCombo(); });
        AddColumnButton(_leftColumn, 1, "l1", "L1", font, false, delegate { PlaySingleMove("l1", HashLight[0], false); });
        AddColumnButton(_leftColumn, 2, "l2", "L2", font, false, delegate { PlaySingleMove("l2", HashLight[1], false); });
        AddColumnButton(_leftColumn, 3, "l3", "L3", font, false, delegate { PlaySingleMove("l3", HashLight[2], false); });
        AddColumnButton(_leftColumn, 4, "l4", "L4", font, false, delegate { PlaySingleMove("l4", HashLight[3], false); });
        AddColumnButton(_leftColumn, 5, "m1", "M1", font, false, delegate { PlaySingleMove("m1", HashMedium[0], false); });
        AddColumnButton(_leftColumn, 6, "m2", "M2", font, false, delegate { PlaySingleMove("m2", HashMedium[1], false); });
        AddColumnButton(_leftColumn, 7, "heavy", zh ? "重击" : "HEAVY", font, true, delegate { PlaySingleMove("heavy", HashHeavy, true); });

        // Right column: R×3, SP1, SP2, SP3, 木桩, 慢放, 暂停, 复位 (8 buttons, symmetric with left)
        AddColumnButton(_rightColumn, 0, "r3", "R×3", font, false, delegate { PlayRangedBurst(); });
        AddColumnButton(_rightColumn, 1, "sp1", "SP1", font, true, delegate { PlaySingleMove("sp1", HashSpecial[0], true); });
        AddColumnButton(_rightColumn, 2, "sp2", "SP2", font, true, delegate { PlaySingleMove("sp2", HashSpecial[1], true); });
        AddColumnButton(_rightColumn, 3, "sp3", "SP3", font, true, delegate { StartSp3Preview(); });
        _dummyButtonLabel = AddColumnButton(_rightColumn, 4, "dummy", zh ? Sp3DummyNamesZh[0] : Sp3DummyNamesEn[0], font, false, delegate { CycleSp3Dummy(); });
        _speedButtonLabel = AddColumnButton(_rightColumn, 5, "speed", zh ? "慢放 1×" : "1×", font, false, delegate { CycleSpeed(); });
        _pauseButtonLabel = AddColumnButton(_rightColumn, 6, "pause", zh ? "暂停" : "PAUSE", font, false, delegate { TogglePause(); });
        AddColumnButton(_rightColumn, 7, "reset", zh ? "复位" : "RESET", font, false, delegate { ResetView(); });

        // Top-right exit button visible only during SP3 preview
        UILabel sp3ExitLbl;
        _sp3ExitButtonGo = CreateButton(
            _uiRoot,
            "sp3_exit",
            zh ? "退出 SP3" : "EXIT SP3",
            font,
            150,
            48,
            22,
            true,
            delegate { StopSp3Preview(); },
            out sp3ExitLbl);
        _sp3ExitButtonGo.SetActive(false);

        _uiBuilt = true;
        PlaceUI();
        RefreshUIVisibility();
        return true;
    }

    private UILabel AddColumnButton(GameObject parent, int index, string key, string text, Font font, bool accent, System.Action onClick)
    {
        const int btnW = 132;
        const int btnH = 44;
        const int gap = 8;

        UILabel lbl;
        GameObject go = CreateButton(parent, key, text, font, btnW, btnH, 21, accent, onClick, out lbl);
        go.transform.localPosition = new Vector3(0f, -index * (btnH + gap), 0f);
        UIWidget bg = go.GetComponent<UIWidget>();
        _buttons.Add(new ButtonSlot { Key = key, Bg = bg, Label = lbl, Accent = accent });
        return lbl;
    }

    private GameObject CreateButton(GameObject parent, string key, string text, Font font, int width, int height, int fontSize, bool accent, System.Action onClick, out UILabel labelOut)
    {
        GameObject go = NGUITools.AddChild(parent);
        go.name = "Btn_" + key;
        go.layer = gameObject.layer;

        if (_btnAtlas != null && !string.IsNullOrEmpty(_btnSpriteName))
        {
            UISprite bg = go.AddComponent<UISprite>();
            bg.atlas = _btnAtlas;
            bg.spriteName = _btnSpriteName;
            bg.type = _btnSpriteType;
            bg.width = width;
            bg.height = height;
            bg.depth = 5;
            bg.color = GetButtonNormalColor(accent);
        }
        else
        {
            UITexture bg = go.AddComponent<UITexture>();
            bg.mainTexture = _solidTex;
            Shader uiSh = ShaderFallback.Find("EBG/UI/BlendColored");
            if (uiSh != null) bg.shader = uiSh;
            bg.width = width;
            bg.height = height;
            bg.depth = 5;
            bg.color = GetButtonNormalColor(accent);
        }

        BoxCollider col = go.AddComponent<BoxCollider>();
        col.size = new Vector3(width, height, 1f);

        UIEventListener listener = UIEventListener.Get(go);
        listener.onClick = delegate { if (onClick != null) onClick(); };

        GameObject lblGo = NGUITools.AddChild(go);
        lblGo.name = "Label";
        lblGo.layer = gameObject.layer;
        UILabel lbl = lblGo.AddComponent<UILabel>();
        lbl.trueTypeFont = font;
        lbl.fontSize = fontSize;
        lbl.text = text;
        lbl.alignment = NGUIText.Alignment.Center;
        lbl.overflowMethod = UILabel.Overflow.ShrinkContent;
        lbl.width = width - 12;
        lbl.height = height - 6;
        lbl.depth = 6;
        lbl.color = Color.white;
        lbl.effectStyle = UILabel.Effect.Outline;
        lbl.effectColor = new Color(0f, 0f, 0f, 0.85f);

        labelOut = lbl;
        return go;
    }

    private static Color GetButtonNormalColor(bool accent)
    {
        return accent
            ? new Color(0.16f, 0.72f, 0.30f, 0.96f)
            : new Color(0.11f, 0.54f, 0.24f, 0.90f);
    }

    private static Color GetButtonActiveColor()
    {
        return new Color(0.32f, 0.95f, 0.48f, 1.0f);
    }

    private void HighlightButton(string activeKey)
    {
        for (int i = 0; i < _buttons.Count; i++)
        {
            ButtonSlot b = _buttons[i];
            if (b.Bg == null) continue;
            bool selected = (!string.IsNullOrEmpty(activeKey) && b.Key == activeKey) || (b.Key == "pause" && _paused);
            b.Bg.color = selected ? GetButtonActiveColor() : GetButtonNormalColor(b.Accent);
        }
    }

    private void UpdateSpeedLabel()
    {
        if (_speedButtonLabel == null) return;
        bool zh = IsChineseUI();
        float s = SpeedSteps[_speedIndex];
        if (s >= 0.99f) _speedButtonLabel.text = zh ? "慢放 1×" : "1×";
        else if (s >= 0.45f) _speedButtonLabel.text = zh ? "慢放 0.5×" : "0.5×";
        else _speedButtonLabel.text = zh ? "慢放 0.2×" : "0.2×";
    }

    private void UpdatePauseLabel()
    {
        if (_pauseButtonLabel != null)
        {
            bool zh = IsChineseUI();
            _pauseButtonLabel.text = _paused ? (zh ? "继续" : "RESUME") : (zh ? "暂停" : "PAUSE");
        }
        HighlightButton(_activeButtonKey);
    }

    private void PlaceUI()
    {
        if (!_uiBuilt || _uiRoot == null) return;
        Camera cam = NGUITools.FindCameraForLayer(gameObject.layer);
        if (cam == null) return;

        _lastScreenW = Screen.width;
        _lastScreenH = Screen.height;

        Transform t = _uiRoot.transform;
        Vector3 bl = t.InverseTransformPoint(cam.ViewportToWorldPoint(new Vector3(0f, 0f, 0f)));
        Vector3 br = t.InverseTransformPoint(cam.ViewportToWorldPoint(new Vector3(1f, 0f, 0f)));
        Vector3 tl = t.InverseTransformPoint(cam.ViewportToWorldPoint(new Vector3(0f, 1f, 0f)));
        Vector3 tr = t.InverseTransformPoint(cam.ViewportToWorldPoint(new Vector3(1f, 1f, 0f)));

        // Entry button: bottom-right safe area below Special Moves list.
        if (_entryButtonGo != null)
        {
            _entryButtonGo.transform.localPosition = new Vector3(br.x - 134f, br.y + 62f, 0f);
        }

        // Left melee bar (8 buttons, total height ~408): comfortably below top back button.
        if (_leftColumn != null)
        {
            float leftTopY = Mathf.Lerp(bl.y, tl.y, 0.82f);
            _leftColumn.transform.localPosition = new Vector3(bl.x + 90f, leftTopY, 0f);
        }

        // Right special/playback bar (8 buttons, symmetric with left): aligned at 0.82f.
        if (_rightColumn != null)
        {
            float rightTopY = Mathf.Lerp(br.y, tr.y, 0.82f);
            _rightColumn.transform.localPosition = new Vector3(br.x - 90f, rightTopY, 0f);
        }

        if (_sp3ExitButtonGo != null)
        {
            _sp3ExitButtonGo.transform.localPosition = new Vector3(tr.x - 110f, tr.y - 54f, 0f);
        }
    }

    private void RefreshUIVisibility()
    {
        if (!_uiBuilt) return;
        bool isBot = _heroData != null && !_heroData.IsTower();
        if (_entryButtonGo != null)
        {
            _entryButtonGo.SetActive(isBot && !_active);
        }
        if (_controlsRoot != null)
        {
            _controlsRoot.SetActive(isBot && _active && !_sp3Playing);
        }
        if (_sp3ExitButtonGo != null)
        {
            _sp3ExitButtonGo.SetActive(isBot && _active && _sp3Playing);
        }
    }

    // -------------------------------------------------------------------------
    // SP3 Director Preview (supports vanilla SP3 & hot-reloaded sp3_scripts/*.json)
    // -------------------------------------------------------------------------

    private void CycleSp3Dummy()
    {
        _sp3DummyIndex = (_sp3DummyIndex + 1) % Sp3DummyModelIds.Length;
        if (_dummyButtonLabel != null)
        {
            bool zh = IsChineseUI();
            _dummyButtonLabel.text = zh ? Sp3DummyNamesZh[_sp3DummyIndex] : Sp3DummyNamesEn[_sp3DummyIndex];
        }
    }

    private void StartSp3Preview()
    {
        if (!_active || _sp3Playing || _fightGo == null) return;
        PlayerReferences refs = _fightGo.GetComponent<PlayerReferences>();
        if (refs == null || refs.SpecialStagePrefab == null)
        {
            EB.Debug.LogWarning("[TftfBotShowcase] No SpecialStagePrefab on " + _loadedModelId);
            return;
        }
        StopActiveMoveAndCoroutines();
        _sp3Playing = true;
        RefreshUIVisibility();
        _sp3Routine = StartCoroutine(PlaySp3PreviewCoroutine(refs.SpecialStagePrefab));
    }

    private IEnumerator PlaySp3PreviewCoroutine(GameObject stagePrefab)
    {
        string dummyId = Sp3DummyModelIds[_sp3DummyIndex];
        bool dummyDone = false;
        GameObject dummyGo = null;
        TFormAssetManager.Instance.LoadAndUse(
            dummyId,
            TFormAssetManager.eASSET_TYPE.Character,
            _spawnPos + Vector3.right * 6f,
            Quaternion.Euler(0f, -90f, 0f),
            _actorLoader != null && _actorLoader.world != null ? _actorLoader.world.transform : null,
            delegate (GameObject go)
            {
                dummyGo = go;
                dummyDone = true;
            });

        float waited = 0f;
        while (!dummyDone && waited < 10f)
        {
            waited += UnityEngine.Time.unscaledDeltaTime;
            yield return null;
        }

        if (!_sp3Playing || !_active || _fightGo == null || dummyGo == null)
        {
            if (dummyGo != null && TFormAssetManager.Instance != null)
            {
                TFormAssetManager.Instance.Unuse(dummyId, dummyGo, TFormAssetManager.eASSET_TYPE.Character);
            }
            StopSp3Preview();
            yield break;
        }

        _sp3DummyGo = dummyGo;
        _sp3DummyLoadedId = dummyId;
        PlayerController dpc = dummyGo.GetComponent<PlayerController>();
        if (dpc != null) dpc.enabled = false;
        CharacterDamage ddmg = dummyGo.GetComponent<CharacterDamage>();
        if (ddmg != null) ddmg.enabled = false;
        PrefabLib dlib = dummyGo.GetComponent<PrefabLib>();
        if (dlib != null) dlib.RegisterAll(string.Empty);
        MoveSet dms = dummyGo.GetComponent<MoveSet>();
        if (dms != null) dms.LoadMoves();

        GameObject stageGo = Instantiate(stagePrefab);
        stageGo.transform.position = _spawnPos;
        stageGo.transform.rotation = Quaternion.identity;
        stageGo.SetActive(true);
        TFormMatineeStage stage = stageGo.GetComponent<TFormMatineeStage>();
        if (stage == null)
        {
            Destroy(stageGo);
            StopSp3Preview();
            yield break;
        }
        _sp3Stage = stage;
        stage.position = _spawnPos;
        stage.rotation = Quaternion.identity;

        // Hot-reload SP3 director script (if Server/data/sp3_scripts/<bot>.json exists)
        yield return StartCoroutine(TftfSp3RuntimeCompiler.ApplyCoroutine(stage, _loadedModelId));
        if (!_sp3Playing || stage == null || _fightGo == null)
        {
            StopSp3Preview();
            yield break;
        }

        _sp3PrevCam = (_actorLoader != null && _actorLoader.Camera != null) ? _actorLoader.Camera : Camera.main;
        _sp3PrevCamWasEnabled = _sp3PrevCam != null && _sp3PrevCam.enabled;

        stage.AssignActor(0, _fightGo);
        stage.AssignActor(1, _sp3DummyGo);
        stage._resetActorsOnStop = true;
        stage._resetCurvesOnStop = true;

        stage.onStartCameraSwitchCallback = delegate
        {
            if (_sp3PrevCam != null) _sp3PrevCam.enabled = false;
            if (_sp3Stage != null && _sp3Stage.StageCamera != null)
            {
                Camera sc = _sp3Stage.StageCamera.GetComponent<Camera>();
                if (sc != null)
                {
                    if (_sp3PrevCam != null)
                    {
                        sc.depth = _sp3PrevCam.depth;
                        sc.clearFlags = _sp3PrevCam.clearFlags;
                        sc.backgroundColor = _sp3PrevCam.backgroundColor;
                    }
                    sc.enabled = true;
                }
            }
        };
        stage.onStageStartCallback = delegate
        {
            if (_sp3Stage != null) _sp3Stage.transform.position = _spawnPos;
        };
        stage.onStageFinishedCallback = delegate
        {
            StopSp3Preview();
        };

        stage.Play(mirror: false, destroyStageOnCompletion: true);
        _sp3Routine = null;
    }

    private void StopSp3Preview()
    {
        if (_sp3Routine != null)
        {
            StopCoroutine(_sp3Routine);
            _sp3Routine = null;
        }
        bool wasPlaying = _sp3Playing;
        _sp3Playing = false;

        if (_sp3Stage != null)
        {
            TFormMatineeStage st = _sp3Stage;
            _sp3Stage = null;
            st.onStageFinishedCallback = null;
            st.onStartCameraSwitchCallback = null;
            st.onStageStartCallback = null;
            try
            {
                if (st.IsPlaying) st.Stop();
            }
            catch { }
            if (st != null && st.gameObject != null)
            {
                Destroy(st.gameObject);
            }
        }

        if (_sp3DummyGo != null)
        {
            if (!string.IsNullOrEmpty(_sp3DummyLoadedId) && TFormAssetManager.Instance != null)
            {
                TFormAssetManager.Instance.Unuse(_sp3DummyLoadedId, _sp3DummyGo, TFormAssetManager.eASSET_TYPE.Character);
            }
            else
            {
                Destroy(_sp3DummyGo);
            }
            _sp3DummyGo = null;
            _sp3DummyLoadedId = null;
        }

        if (_sp3PrevCam != null)
        {
            _sp3PrevCam.enabled = _sp3PrevCamWasEnabled;
            _sp3PrevCam = null;
        }

        if (wasPlaying && _fightGo != null && _actorLoader != null && _actorLoader.world != null)
        {
            _fightGo.transform.SetParent(_actorLoader.world.transform, true);
            _fightGo.transform.position = _spawnPos;
            _fightGo.transform.rotation = StandardRightRotation;
            if (_fightAnimator != null)
            {
                _fightAnimator.applyRootMotion = false;
            }
            ResetActiveEffects();
            PlayIdleSafe(0f);
        }

        RefreshUIVisibility();
    }
}
