using System;
using System.Collections.Generic;
using UnityEngine;

public static class TftfRosterHelper
{
	private static readonly HashSet<HeroData> _unownedSet = new HashSet<HeroData>();
	private static Material _grayscaleMat;

	public static bool IsUnowned(HeroData hero)
	{
		return hero != null && _unownedSet.Contains(hero);
	}

	public static Material GetGrayscaleMaterial()
	{
		if (_grayscaleMat == null)
		{
			Shader shader = Shader.Find("EBG/UI/BlendDesaturate");
			if (shader != null)
			{
				_grayscaleMat = new Material(shader);
			}
		}
		return _grayscaleMat;
	}

	public static List<HeroData> AppendUnownedBots(List<HeroData> owned)
	{
		_unownedSet.Clear();
		List<HeroData> result = (owned != null) ? new List<HeroData>(owned) : new List<HeroData>();
		if (BCGManager.Instance == null || BCGManager.Instance.BaseBlueprintData == null)
		{
			return result;
		}

		HashSet<string> ownedChars = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
		for (int i = 0; i < result.Count; i++)
		{
			HeroData h = result[i];
			if (h != null && h.blueprint != null && !string.IsNullOrEmpty(h.blueprint.Character))
			{
				ownedChars.Add(h.blueprint.Character);
			}
		}

		Dictionary<string, TFBCGBlueprintBase> bestByChar = new Dictionary<string, TFBCGBlueprintBase>(StringComparer.OrdinalIgnoreCase);
		foreach (KeyValuePair<string, TFBCGBlueprintBase> kvp in BCGManager.Instance.BaseBlueprintData)
		{
			TFBCGBlueprintBase bp = kvp.Value;
			if (bp == null || !bp.IsHero()) continue;
			if (string.IsNullOrEmpty(bp.Character) || string.IsNullOrEmpty(bp.Blueprint)) continue;
			if (ownedChars.Contains(bp.Character)) continue;
			if (bp.Character.StartsWith("npc_", StringComparison.OrdinalIgnoreCase)) continue;
			if (bp.Blueprint.StartsWith("sharkticon_", StringComparison.OrdinalIgnoreCase)) continue;
			if (bp.Blueprint.StartsWith("fte_", StringComparison.OrdinalIgnoreCase)) continue;

			TFBCGBlueprintBase cur;
			if (!bestByChar.TryGetValue(bp.Character, out cur))
			{
				bestByChar[bp.Character] = bp;
			}
			else
			{
				// Prefer 4-star (or highest rarity <= 4) as representative silhouette
				bool bpPreferred = bp.Rarity <= 4;
				bool curPreferred = cur.Rarity <= 4;
				if ((bpPreferred && !curPreferred) ||
					(bpPreferred == curPreferred && bp.Rarity > cur.Rarity))
				{
					bestByChar[bp.Character] = bp;
				}
			}
		}

		foreach (KeyValuePair<string, TFBCGBlueprintBase> kvp in bestByChar)
		{
			HeroData stub = HeroData.CreateForDisplay(kvp.Value.Blueprint, 1, 1);
			if (stub != null && stub.isValid)
			{
				_unownedSet.Add(stub);
				result.Add(stub);
			}
		}
		return result;
	}

	public static List<HeroData> SortAndFilterWithUnowned(List<HeroData> entities, BCGHelper.SortFilterParams sortFilterParams, bool pushEvolveReady)
	{
		if (entities == null || entities.Count == 0)
		{
			return new List<HeroData>();
		}

		List<HeroData> owned = new List<HeroData>();
		List<HeroData> unowned = new List<HeroData>();
		for (int i = 0; i < entities.Count; i++)
		{
			HeroData h = entities[i];
			if (h == null) continue;
			if (_unownedSet.Contains(h)) unowned.Add(h);
			else owned.Add(h);
		}

		List<HeroData> sortedOwned = BCGFilterAndSort.SortAndFilterHeroes(owned, new BCGFilterAndSort.Config(sortFilterParams));
		if (pushEvolveReady && sortedOwned.Count > 0)
		{
			List<HeroData> evolvable = new List<HeroData>();
			List<HeroData> others = new List<HeroData>();
			for (int i = 0; i < sortedOwned.Count; i++)
			{
				HeroData h = sortedOwned[i];
				if (h != null)
				{
					if (h.isEvolvable) evolvable.Add(h);
					else others.Add(h);
				}
			}
			List<HeroData> merged = new List<HeroData>(evolvable.Count + others.Count);
			merged.AddRange(evolvable);
			merged.AddRange(others);
			sortedOwned = merged;
		}

		if (unowned.Count > 0 && sortFilterParams.TierFilter == 0UL)
		{
			List<HeroData> sortedUnowned = BCGFilterAndSort.SortAndFilterHeroes(unowned, new BCGFilterAndSort.Config(sortFilterParams));
			sortedOwned.AddRange(sortedUnowned);
		}
		return sortedOwned;
	}
}
