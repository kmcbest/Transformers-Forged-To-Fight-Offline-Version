using System;
using System.Collections.Generic;
using System.IO;
using EB;
using UnityEngine;

/// <summary>
/// Runtime 9.2.0-style UI polish for 3.1.0 client:
/// 1) PauseMenuPopup Resume/Quit buttons upgraded from flat green HudUIAtlas.BtnMain
///    to the official 40x40 9-sliced glossy emerald-gradient MainUIAtlas.btnMain texture.
/// 2) Combat HUD & PauseMenu HudHealthBar upgraded to the native 9.2.0 128x72 HD
///    rarity health bar frame PNGs (black backing + beveled metallic rarity border +
///    right-side mechanical tab), rendered at localScale 0.5x for native HD crispness.
/// </summary>
public static class TftfUiPolish
{
	// Official 40x40 MainUIAtlasHdPrefab "btnMain" sliced button sprite (border 5,5,5,5).
	private const string BtnMainPngBase64 =
		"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";

	private static Texture2D _btnMainTex;
	private static readonly Dictionary<int, Texture2D> _hpFrameTexCache = new Dictionary<int, Texture2D>();

	private static Texture2D GetBtnMainTexture()
	{
		if (_btnMainTex != null) return _btnMainTex;
		try
		{
			byte[] png = Convert.FromBase64String(BtnMainPngBase64);
			Texture2D tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
			if (tex.LoadImage(png, false))
			{
				tex.name = "TftfBtnMainTex";
				tex.wrapMode = TextureWrapMode.Clamp;
				tex.filterMode = FilterMode.Bilinear;
				tex.Apply(false, true);
				_btnMainTex = tex;
			}
			else
			{
				UnityEngine.Object.Destroy(tex);
			}
		}
		catch (Exception ex)
		{
			UnityEngine.Debug.LogWarning("[TftfUiPolish] btnMain texture decode failed: " + ex.Message);
		}
		return _btnMainTex;
	}

	private static Texture2D GetHpFrameTexture(int rarity)
	{
		int key = (rarity >= 1 && rarity <= 5) ? rarity : 0;
		Texture2D cached;
		if (_hpFrameTexCache.TryGetValue(key, out cached) && cached != null)
		{
			return cached;
		}

		string rel = "tftf/base/assets/ui/bundles/uitextures/fte/atlases/hp_frame_rarity_" + key + ".png";
		string fullPath = Path.Combine(Application.persistentDataPath, rel);
		if (!File.Exists(fullPath))
		{
			return null;
		}
		try
		{
			byte[] bytes = File.ReadAllBytes(fullPath);
			Texture2D tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
			if (tex.LoadImage(bytes, false))
			{
				tex.name = "TftfHpFrame_" + key;
				tex.wrapMode = TextureWrapMode.Clamp;
				tex.filterMode = FilterMode.Bilinear;
				tex.Apply(false, true);
				_hpFrameTexCache[key] = tex;
				return tex;
			}
			UnityEngine.Object.Destroy(tex);
		}
		catch (Exception ex)
		{
			UnityEngine.Debug.LogWarning("[TftfUiPolish] load hp frame failed (" + fullPath + "): " + ex.Message);
		}
		return null;
	}

	public static void StylePauseMenuButtons(GameObject pauseRoot)
	{
		if (pauseRoot == null) return;
		StylePauseButtonContainer(pauseRoot, "ResumeButtonContainer");
		StylePauseButtonContainer(pauseRoot, "QuitButtonContainer");
	}

	private static void StylePauseButtonContainer(GameObject pauseRoot, string containerName)
	{
		GameObject container = Util.GetObjectExactMatch(pauseRoot, containerName);
		if (container == null) return;

		UIButton btn = container.GetComponentInChildren<UIButton>(true);
		if (btn == null) return;

		UISprite bg = null;
		if (btn.tweenTarget != null)
		{
			bg = btn.tweenTarget.GetComponent<UISprite>();
		}
		if (bg == null)
		{
			UISprite[] sprites = container.GetComponentsInChildren<UISprite>(true);
			for (int i = 0; i < sprites.Length; i++)
			{
				if (sprites[i] != null && string.Equals(sprites[i].spriteName, "BtnMain", StringComparison.OrdinalIgnoreCase))
				{
					bg = sprites[i];
					break;
				}
			}
		}
		if (bg == null) return;

		Texture2D tex = GetBtnMainTexture();
		if (tex == null) return;

		Shader sh = Shader.Find("Unlit/Transparent Colored");
		if (sh == null) sh = bg.shader;

		Transform parent = bg.transform.parent;
		if (parent == null) return;

		Transform existing = parent.Find("TftfBtnMainTex");
		UITexture uiTex;
		if (existing != null)
		{
			uiTex = existing.GetComponent<UITexture>();
		}
		else
		{
			GameObject go = new GameObject("TftfBtnMainTex");
			go.layer = bg.gameObject.layer;
			go.transform.SetParent(parent, false);
			go.transform.localPosition = bg.transform.localPosition;
			go.transform.localRotation = bg.transform.localRotation;
			go.transform.localScale = bg.transform.localScale;
			uiTex = go.AddComponent<UITexture>();
		}

		if (uiTex != null)
		{
			uiTex.shader = sh;
			uiTex.mainTexture = tex;
			uiTex.type = UIBasicSprite.Type.Sliced;
			uiTex.border = new Vector4(5f, 5f, 5f, 5f);
			uiTex.pivot = bg.pivot;
			uiTex.width = bg.width;
			uiTex.height = bg.height;
			uiTex.depth = bg.depth;
			uiTex.color = Color.white;
			uiTex.alpha = 1f;
			uiTex.MarkAsChanged();

			// Keep bg enabled with tiny non-zero alpha (> 0.001f) so NGUI UICamera raycast
			// still accepts clicks on bg's BoxCollider while hiding the flat green sprite.
			bg.enabled = true;
			bg.color = new Color(1f, 1f, 1f, 0.01f);
			bg.MarkAsChanged();
			btn.tweenTarget = uiTex.gameObject;
			btn.defaultColor = Color.white;
			btn.hover = new Color(1.06f, 1.06f, 1.06f, 1f);
			btn.pressed = new Color(0.82f, 0.82f, 0.82f, 1f);
		}
	}

	public static void ApplyHealthBarRarityFrameFromPlayerInfo(UILabel stars, int rarity)
	{
		if (stars == null || rarity <= 0) return;
		Transform p = stars.transform;
		HudHealthBar bar = null;
		for (int i = 0; i < 6 && p != null && bar == null; i++, p = p.parent)
		{
			bar = p.GetComponentInChildren<HudHealthBar>(true);
		}
		if (bar != null)
		{
			ApplyHealthBarRarityFrame(bar, rarity);
		}
	}

	public static void ApplyHealthBarRarityFrame(HudHealthBar bar, int rarity)
	{
		if (bar == null || rarity <= 0) return;

		UISprite rim = null;
		UISprite[] sprites = bar.GetComponentsInChildren<UISprite>(true);
		for (int i = 0; i < sprites.Length; i++)
		{
			if (sprites[i] != null && sprites[i].name == "Rim")
			{
				rim = sprites[i];
				break;
			}
		}
		if (rim == null) return;

		Transform parent = rim.transform.parent;
		if (parent == null) return;

		Texture2D frameTex = GetHpFrameTexture(rarity);
		if (frameTex == null) return;

		// Determine FillBar widget & depth so the 9.2.0 frame (black backing + metallic border)
		// sits cleanly behind FillBar while FillBar nests inside the inner black border slot.
		int fillDepth = rim.depth;
		UIWidget fillWidget = null;
		UIWidget[] widgets = bar.GetComponentsInChildren<UIWidget>(true);
		for (int i = 0; i < widgets.Length; i++)
		{
			if (widgets[i] != null && widgets[i].name == "FillBar")
			{
				fillWidget = widgets[i];
				fillDepth = widgets[i].depth;
				break;
			}
		}

		Transform existing = parent.Find("TftfHpFrame920");
		UITexture frame;
		if (existing != null)
		{
			frame = existing.GetComponent<UITexture>();
		}
		else
		{
			GameObject go = new GameObject("TftfHpFrame920");
			go.layer = rim.gameObject.layer;
			go.transform.SetParent(parent, false);
			go.transform.localRotation = rim.transform.localRotation;
			frame = go.AddComponent<UITexture>();
		}

		if (frame != null)
		{
			Shader sh = Shader.Find("Unlit/Transparent Colored");
			if (sh == null) sh = rim.shader;

			// Uniform scale (s = targetH / 72) with native height=72 preserves the exact 1:1 slant angle
			// of the 9.2.0 128x72 HD texture so both slanted ends stay strictly parallel to FillBar.
			float expandW = 14f;
			float targetH = rim.height + 9f; // 36 + 9 = 45px -> inner dark slot = 48/72 * 45 = 30px
			float uniformScale = targetH / 72f;
			Vector2 po = rim.pivotOffset;
			Vector3 basePos = rim.transform.localPosition;
			Vector3 baseScale = rim.transform.localScale;
			bool flippedH = (rim.flip == UIBasicSprite.Flip.Horizontally || rim.flip == UIBasicSprite.Flip.Both);
			float tipShift = flippedH ? -1f : 1f;

			frame.shader = sh;
			frame.mainTexture = frameTex;
			frame.type = UIBasicSprite.Type.Sliced;
			frame.flip = rim.flip;
			// NGUI Vector4 border = (left, bottom, right, top) in texture pixels.
			// Only columns x=60..64 are strictly flat between the top-left and bottom-right 45-deg miter joints.
			frame.border = new Vector4(60f, 0f, 64f, 0f);
			frame.pivot = rim.pivot;
			frame.width = Mathf.RoundToInt((rim.width + expandW) / uniformScale);
			frame.height = 72;
			frame.transform.localScale = new Vector3(baseScale.x * uniformScale, baseScale.y * uniformScale, baseScale.z);

			float expandH = targetH - rim.height;
			float dx = (po.x - 0.5f) * expandW + tipShift;
			float dy = (po.y - 0.5f) * expandH - 0.5f;
			frame.transform.localPosition = new Vector3(basePos.x + dx, basePos.y + dy, basePos.z);

			frame.depth = Mathf.Min(rim.depth, fillDepth) - 1;
			frame.color = Color.white;
			frame.alpha = 1f;
			frame.MarkAsChanged();

			// Inset FillBar slightly once so the blue bar nests symmetrically inside the 30px dark inner slot.
			if (fillWidget != null && Mathf.Abs(fillWidget.transform.localScale.y) > 0.95f)
			{
				Vector3 fs = fillWidget.transform.localScale;
				fillWidget.transform.localScale = new Vector3(fs.x * 0.98f, fs.y * 0.85f, fs.z);
				Vector2 fpo = fillWidget.pivotOffset;
				Vector3 fp = fillWidget.transform.localPosition;
				float fdx = (0.5f - fpo.x) * (fillWidget.width * 0.02f);
				float fdy = (0.5f - fpo.y) * (fillWidget.height * 0.15f) + 0.5f;
				fillWidget.transform.localPosition = new Vector3(fp.x + fdx, fp.y + fdy, fp.z);
			}

			// Hide legacy thin 3.1.0 Rim so 9.2.0 native beveled frame + inner black line shine cleanly.
			rim.enabled = false;
		}
	}
}
