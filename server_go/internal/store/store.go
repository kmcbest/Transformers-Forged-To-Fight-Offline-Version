package store

import (
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

// Store reads and writes .fakeserver-* profile state files compatible with Legible.
type Store struct {
	Dir string
}

func New(logDir, workDir string) *Store {
	dir := strings.TrimSpace(logDir)
	if dir == "" {
		dir = filepath.Join(workDir, "Server", "logs")
	}
	return &Store{Dir: dir}
}

func (s *Store) path(name string) string {
	return filepath.Join(s.Dir, name)
}

func (s *Store) readLines(name string) ([]string, bool) {
	raw, err := os.ReadFile(s.path(name))
	if err != nil {
		return nil, false
	}
	parts := strings.Split(string(raw), "\n")
	out := make([]string, 0, len(parts))
	for _, line := range parts {
		t := strings.TrimSpace(line)
		if t != "" {
			out = append(out, t)
		}
	}
	return out, true
}

// HeroProgress mirrors .fakeserver-heroes lines: bid|rank|level|xp|sig_lvl.
type HeroProgress struct {
	Rank   int
	Level  int
	XP     int
	SigLvl int
}

func (s *Store) LoadAllHeroProgress() map[string]HeroProgress {
	out := make(map[string]HeroProgress)
	lines, ok := s.readLines(".fakeserver-heroes")
	if !ok {
		return out
	}
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) == 0 || f[0] == "" {
			continue
		}
		rank := parseIntField(f, 1, 1)
		level := parseIntField(f, 2, 1)
		xp := parseIntField(f, 3, 0)
		sig := parseIntField(f, 4, 0)
		if sig < 0 {
			sig = 0
		} else if sig > 100 {
			sig = 100
		}
		out[f[0]] = HeroProgress{Rank: rank, Level: level, XP: xp, SigLvl: sig}
	}
	return out
}

func (s *Store) LoadOwnedBots(starters []string) []string {
	lines, ok := s.readLines(".fakeserver-owned")
	if !ok || len(lines) == 0 {
		res := make([]string, len(starters))
		copy(res, starters)
		return res
	}
	return lines
}

// LoadEvoCounts returns saved counts from .fakeserver-evos and whether the file existed.
func (s *Store) LoadEvoCounts() (map[string]int, bool) {
	lines, ok := s.readLines(".fakeserver-evos")
	if !ok {
		return nil, false
	}
	out := make(map[string]int, len(lines))
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 2 && f[0] != "" {
			out[f[0]] = parseIntField(f, 1, 0)
		}
	}
	return out, true
}

// LoadQuestHeroHPs parses T|bid|hp lines from .fakeserver-hp.
func (s *Store) LoadQuestHeroHPs() map[string]float64 {
	out := make(map[string]float64)
	lines, ok := s.readLines(".fakeserver-hp")
	if !ok {
		return out
	}
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 3 && f[0] == "T" && f[1] != "" {
			v, err := strconv.ParseFloat(f[2], 64)
			if err != nil {
				v = 1.0
			}
			out[f[1]] = clampHP(v)
		}
	}
	return out
}

// LoadQuestEnemyHPs parses E|qid|x,y|hp lines from .fakeserver-hp keyed by "qid|x,y".
func (s *Store) LoadQuestEnemyHPs() map[string]float64 {
	out := make(map[string]float64)
	lines, ok := s.readLines(".fakeserver-hp")
	if !ok {
		return out
	}
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 4 && f[0] == "E" && f[1] != "" && f[2] != "" {
			v, err := strconv.ParseFloat(f[3], 64)
			if err != nil {
				v = 1.0
			}
			out[f[1]+"|"+f[2]] = clampHP(v)
		}
	}
	return out
}

// Position mirrors Q|qid|x|y|1|pending|completed|cleared[|battleX|battleY] in .fakeserver-state.
type Position struct {
	QID       string
	X         int
	Y         int
	Pending   bool
	Completed bool
	Cleared   []string
	HasBattle bool
	BattleX   int
	BattleY   int
}

// BattleCoords returns the pending battle tile coordinates, falling back to (X, Y) for legacy saves.
func (p Position) BattleCoords() (int, int) {
	if p.HasBattle {
		return p.BattleX, p.BattleY
	}
	return p.X, p.Y
}

// ServerState mirrors .fakeserver-state.
type ServerState struct {
	Team            []string
	Positions       []Position
	ActiveQID       string
	CompletedQuests []string
	MasteredQuests  []string
	Explored        map[string][]string
}

func (s *Store) LoadState() ServerState {
	st := ServerState{
		Explored: make(map[string][]string),
	}
	raw, err := os.ReadFile(s.path(".fakeserver-state"))
	if err != nil {
		return st
	}
	for _, line := range strings.Split(string(raw), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		f := strings.Split(line, "|")
		kind := f[0]
		val := ""
		if len(f) > 1 {
			val = f[1]
		}
		switch kind {
		case "S":
			if val != "" {
				st.Team = strings.Split(val, ",")
			}
		case "A":
			st.ActiveQID = val
		case "C":
			if val != "" {
				st.CompletedQuests = mergeUniqueCSV(st.CompletedQuests, val)
			}
		case "M":
			if val != "" {
				st.MasteredQuests = mergeUniqueCSV(st.MasteredQuests, val)
			}
		case "E":
			if val != "" && len(f) > 2 && f[2] != "" {
				st.Explored[val] = mergeUniqueSemi(st.Explored[val], f[2])
			}
		case "Q":
			if val != "" {
				var cleared []string
				if len(f) > 7 && f[7] != "" {
					cleared = strings.Split(f[7], ";")
				}
				pos := Position{
					QID:       val,
					X:         parseIntField(f, 2, 0),
					Y:         parseIntField(f, 3, 1),
					Pending:   len(f) > 5 && f[5] == "1",
					Completed: len(f) > 6 && f[6] == "1",
					Cleared:   cleared,
				}
				if len(f) > 9 && f[8] != "" && f[9] != "" {
					pos.HasBattle = true
					pos.BattleX = parseIntField(f, 8, pos.X)
					pos.BattleY = parseIntField(f, 9, pos.Y)
				}
				st.Positions = append(st.Positions, pos)
			}
		}
	}
	return st
}

func (s *Store) SaveState(st ServerState) error {
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	lines := make([]string, 0, 8+len(st.Positions)+len(st.Explored))
	lines = append(lines, "S|"+strings.Join(st.Team, ","))
	if st.ActiveQID != "" {
		lines = append(lines, "A|"+st.ActiveQID)
	}
	if len(st.CompletedQuests) > 0 {
		lines = append(lines, "C|"+strings.Join(st.CompletedQuests, ","))
	}
	if len(st.MasteredQuests) > 0 {
		lines = append(lines, "M|"+strings.Join(st.MasteredQuests, ","))
	}
	for qid, pts := range st.Explored {
		if len(pts) > 0 {
			lines = append(lines, "E|"+qid+"|"+strings.Join(pts, ";"))
		}
	}
	for _, pos := range st.Positions {
		pFlag := "0"
		if pos.Pending {
			pFlag = "1"
		}
		cFlag := "0"
		if pos.Completed {
			cFlag = "1"
		}
		line := "Q|" + pos.QID + "|" + strconv.Itoa(pos.X) + "|" + strconv.Itoa(pos.Y) + "|1|" + pFlag + "|" + cFlag + "|" + strings.Join(pos.Cleared, ";")
		if pos.HasBattle {
			line += "|" + strconv.Itoa(pos.BattleX) + "|" + strconv.Itoa(pos.BattleY)
		}
		lines = append(lines, line)
	}
	return os.WriteFile(s.path(".fakeserver-state"), []byte(strings.Join(lines, "\n")), 0o644)
}

func (s *Store) readTeamFile(name string) []string {
	raw, err := os.ReadFile(s.path(name))
	if err != nil {
		return nil
	}
	t := strings.TrimSpace(string(raw))
	if t == "" {
		return nil
	}
	parts := strings.FieldsFunc(t, func(r rune) bool {
		return r == ',' || r == '\n' || r == '\r'
	})
	out := make([]string, 0, len(parts))
	for _, p := range parts {
		if s := strings.TrimSpace(p); s != "" {
			out = append(out, s)
		}
	}
	return out
}

func (s *Store) GetSavedQuestTeam() []string {
	if team := s.readTeamFile(".fakeserver-team-quest"); len(team) > 0 {
		return team
	}
	return s.LoadState().Team
}

func (s *Store) GetSavedRaidTeam(defaultTeam []string) []string {
	if team := s.readTeamFile(".fakeserver-team-raid"); len(team) > 0 {
		return team
	}
	res := make([]string, len(defaultTeam))
	copy(res, defaultTeam)
	return res
}

// LoadMuseumArrivalEnemies returns the persisted 6 randomized enemy BIDs for Museum 1.1.1.
func (s *Store) LoadMuseumArrivalEnemies() []string {
	return s.readTeamFile(".fakeserver-arrival-enemies")
}

// SaveMuseumArrivalEnemies persists (or clears when empty) the 6 randomized enemy BIDs for Museum 1.1.1.
func (s *Store) SaveMuseumArrivalEnemies(bids []string) error {
	p := s.path(".fakeserver-arrival-enemies")
	if len(bids) == 0 {
		err := os.Remove(p)
		if os.IsNotExist(err) {
			return nil
		}
		return err
	}
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(p, []byte(strings.Join(bids, ",")+"\n"), 0o644)
}

// LoadCustomArenaOpponents returns the player-selected enemy BIDs (up to 3) for custom_arena.
func (s *Store) LoadCustomArenaOpponents() []string {
	return s.readTeamFile(".fakeserver-custom-arena")
}

// SaveCustomArenaOpponents persists (or clears when empty) the enemy BIDs for custom_arena.
func (s *Store) SaveCustomArenaOpponents(bids []string) error {
	p := s.path(".fakeserver-custom-arena")
	if len(bids) == 0 {
		err := os.Remove(p)
		if os.IsNotExist(err) {
			return nil
		}
		return err
	}
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(p, []byte(strings.Join(bids, ",")+"\n"), 0o644)
}

func (s *Store) SaveHeroProgress(bid string, rank, level, xp, sigLvl int) error {
	if sigLvl < 0 {
		sigLvl = 0
	} else if sigLvl > 100 {
		sigLvl = 100
	}
	lines, _ := s.readLines(".fakeserver-heroes")
	out := make([]string, 0, len(lines)+1)
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) > 0 && f[0] != bid {
			out = append(out, line)
		}
	}
	out = append(out, bid+"|"+strconv.Itoa(rank)+"|"+strconv.Itoa(level)+"|"+strconv.Itoa(xp)+"|"+strconv.Itoa(sigLvl))
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-heroes"), []byte(strings.Join(out, "\n")+"\n"), 0o644)
}

func (s *Store) DeleteHeroProgress(bids []string) error {
	if len(bids) == 0 {
		return nil
	}
	drop := make(map[string]bool, len(bids))
	for _, b := range bids {
		if b != "" {
			drop[b] = true
		}
	}
	lines, ok := s.readLines(".fakeserver-heroes")
	if !ok {
		return nil
	}
	out := make([]string, 0, len(lines))
	changed := false
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) > 0 && drop[f[0]] {
			changed = true
			continue
		}
		out = append(out, line)
	}
	if !changed {
		return nil
	}
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	content := ""
	if len(out) > 0 {
		content = strings.Join(out, "\n") + "\n"
	}
	return os.WriteFile(s.path(".fakeserver-heroes"), []byte(content), 0o644)
}

func (s *Store) SaveEvoCounts(orderedIDs []string, counts map[string]int, wins int) error {
	lines := make([]string, 0, len(orderedIDs)+1)
	for _, id := range orderedIDs {
		lines = append(lines, id+"|"+strconv.Itoa(counts[id]))
	}
	lines = append(lines, "_wins|"+strconv.Itoa(wins))
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-evos"), []byte(strings.Join(lines, "\n")+"\n"), 0o644)
}

func (s *Store) PlayerGold(isMuseum bool) int {
	if isMuseum {
		return 9999999
	}
	raw, err := os.ReadFile(s.path(".fakeserver-gold"))
	if err != nil {
		return 25000
	}
	t := strings.TrimSpace(string(raw))
	if t == "" {
		return 25000
	}
	v, err := strconv.Atoi(t)
	if err != nil {
		return 25000
	}
	if v < 0 {
		return 0
	}
	return v
}

func (s *Store) AddPlayerGold(isMuseum bool, delta int) int {
	if isMuseum {
		return 9999999
	}
	next := s.PlayerGold(false) + delta
	if next < 0 {
		next = 0
	}
	_ = os.MkdirAll(s.Dir, 0o755)
	_ = os.WriteFile(s.path(".fakeserver-gold"), []byte(strconv.Itoa(next)+"\n"), 0o644)
	return next
}

func (s *Store) PvPCur(isMuseum bool) int {
	if isMuseum {
		return 9999999
	}
	raw, err := os.ReadFile(s.path(".fakeserver-pvpcur"))
	if err != nil {
		return 0
	}
	t := strings.TrimSpace(string(raw))
	if t == "" {
		return 0
	}
	v, err := strconv.Atoi(t)
	if err != nil || v < 0 {
		return 0
	}
	return v
}

func (s *Store) AddPvPCur(isMuseum bool, delta int) int {
	if isMuseum {
		return 9999999
	}
	next := s.PvPCur(false) + delta
	if next < 0 {
		next = 0
	}
	_ = os.MkdirAll(s.Dir, 0o755)
	_ = os.WriteFile(s.path(".fakeserver-pvpcur"), []byte(strconv.Itoa(next)+"\n"), 0o644)
	return next
}

func (s *Store) GrantOwnedBot(starters []string, bid string) bool {
	current := s.LoadOwnedBots(starters)
	for _, b := range current {
		if b == bid {
			return false
		}
	}
	current = append(current, bid)
	_ = os.MkdirAll(s.Dir, 0o755)
	_ = os.WriteFile(s.path(".fakeserver-owned"), []byte(strings.Join(current, "\n")+"\n"), 0o644)
	return true
}

func (s *Store) RemoveOwnedBots(current []string, remove []string) {
	if len(remove) == 0 {
		return
	}
	drop := make(map[string]bool, len(remove))
	for _, b := range remove {
		drop[b] = true
	}
	kept := make([]string, 0, len(current))
	for _, b := range current {
		if !drop[b] {
			kept = append(kept, b)
		}
	}
	_ = os.MkdirAll(s.Dir, 0o755)
	_ = os.WriteFile(s.path(".fakeserver-owned"), []byte(strings.Join(kept, "\n")+"\n"), 0o644)
}

// ForgeState mirrors .fakeserver-forge lines: bid|flvl|fxp|mfl|rankup_discount.
type ForgeState struct {
	Flvl     int
	Fxp      int
	Mfl      int
	Discount int
}

func (s *Store) ReadForgeState(bid string) ForgeState {
	res := ForgeState{Flvl: 0, Fxp: 0, Mfl: 75, Discount: 0}
	lines, ok := s.readLines(".fakeserver-forge")
	if !ok {
		return res
	}
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) > 0 && f[0] == bid {
			res = ForgeState{
				Flvl:     parseIntField(f, 1, 0),
				Fxp:      parseIntField(f, 2, 0),
				Mfl:      parseIntField(f, 3, 75),
				Discount: parseIntField(f, 4, 0),
			}
		}
	}
	return res
}

func (s *Store) SaveForgeState(bid string, st ForgeState) error {
	lines, _ := s.readLines(".fakeserver-forge")
	out := make([]string, 0, len(lines)+1)
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) > 0 && f[0] != bid {
			out = append(out, line)
		}
	}
	out = append(out, bid+"|"+strconv.Itoa(st.Flvl)+"|"+strconv.Itoa(st.Fxp)+"|"+strconv.Itoa(st.Mfl)+"|"+strconv.Itoa(st.Discount))
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-forge"), []byte(strings.Join(out, "\n")+"\n"), 0o644)
}

func (s *Store) DeleteForgeState(bids []string) error {
	if len(bids) == 0 {
		return nil
	}
	drop := make(map[string]bool, len(bids))
	for _, b := range bids {
		if b != "" {
			drop[b] = true
		}
	}
	lines, ok := s.readLines(".fakeserver-forge")
	if !ok {
		return nil
	}
	out := make([]string, 0, len(lines))
	changed := false
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) > 0 && drop[f[0]] {
			changed = true
			continue
		}
		out = append(out, line)
	}
	if !changed {
		return nil
	}
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	content := ""
	if len(out) > 0 {
		content = strings.Join(out, "\n") + "\n"
	}
	return os.WriteFile(s.path(".fakeserver-forge"), []byte(content), 0o644)
}

func (s *Store) MarkRankupDiscount(bid string) {
	st := s.ReadForgeState(bid)
	if st.Flvl > 0 && st.Flvl < st.Mfl {
		st.Discount = 1
		_ = s.SaveForgeState(bid, st)
	}
}

func (s *Store) SetQuestHeroHP(bid string, hp float64) error {
	if bid == "" {
		return nil
	}
	lines, _ := s.readLines(".fakeserver-hp")
	out := make([]string, 0, len(lines)+1)
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 2 && f[0] == "T" && f[1] == bid {
			continue
		}
		out = append(out, line)
	}
	out = append(out, "T|"+bid+"|"+strconv.FormatFloat(clampHP(hp), 'f', -1, 64))
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-hp"), []byte(strings.Join(out, "\n")+"\n"), 0o644)
}

// --- Gacha (.fakeserver-gacha) ---

func (s *Store) GachaStateLines() []string {
	lines, _ := s.readLines(".fakeserver-gacha")
	return lines
}

func (s *Store) GachaStateValue(kind, token string, fallback int) int {
	val := fallback
	for _, line := range s.GachaStateLines() {
		f := strings.Split(line, "|")
		if len(f) >= 3 && f[0] == kind && f[1] == token {
			val = parseIntField(f, 2, fallback)
		}
	}
	return val
}

func (s *Store) SaveGachaValue(kind, token string, value int) error {
	lines := s.GachaStateLines()
	out := make([]string, 0, len(lines)+1)
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 2 && f[0] == kind && f[1] == token {
			continue
		}
		out = append(out, line)
	}
	out = append(out, kind+"|"+token+"|"+strconv.Itoa(value))
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-gacha"), []byte(strings.Join(out, "\n")+"\n"), 0o644)
}

// --- Unlocked bots (.fakeserver-unlocked) ---

func (s *Store) UnlockedBots() []string {
	lines, _ := s.readLines(".fakeserver-unlocked")
	return lines
}

func (s *Store) UnlockBot(bid string) error {
	existing := s.UnlockedBots()
	for _, b := range existing {
		if b == bid {
			return nil
		}
	}
	existing = append(existing, bid)
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(s.path(".fakeserver-unlocked"), []byte(strings.Join(existing, "\n")+"\n"), 0o644)
}

// --- Consumable inventory (.fakeserver-inventory) ---

func initialInventoryCount(name string) int {
	switch name {
	case "repair_kit":
		return 5
	case "team_repair_kit":
		return 2
	case "revive_kit":
		return 2
	default:
		return 0
	}
}

func (s *Store) InventoryCount(name string) int {
	lines, ok := s.readLines(".fakeserver-inventory")
	if !ok {
		return initialInventoryCount(name)
	}
	count := 0
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 2 && f[0] == name {
			count = parseIntField(f, 1, 0)
		}
	}
	return count
}

func (s *Store) UpdateInventoryCount(name string, delta int) error {
	if name == "" {
		return nil
	}
	counts := map[string]int{
		"repair_kit":      initialInventoryCount("repair_kit"),
		"team_repair_kit": initialInventoryCount("team_repair_kit"),
		"revive_kit":      initialInventoryCount("revive_kit"),
	}
	if lines, ok := s.readLines(".fakeserver-inventory"); ok {
		counts = map[string]int{}
		for _, line := range lines {
			f := strings.Split(line, "|")
			if len(f) >= 2 && f[0] != "" {
				counts[f[0]] = parseIntField(f, 1, 0)
			}
		}
	}
	next := counts[name] + delta
	if next < 0 {
		next = 0
	}
	counts[name] = next
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	keys := make([]string, 0, len(counts))
	for k := range counts {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var sb strings.Builder
	for _, k := range keys {
		sb.WriteString(k)
		sb.WriteByte('|')
		sb.WriteString(strconv.Itoa(counts[k]))
		sb.WriteByte('\n')
	}
	return os.WriteFile(s.path(".fakeserver-inventory"), []byte(sb.String()), 0o644)
}

// --- Player XP (.fakeserver-xp) ---

func (s *Store) PlayerXP(isMuseum bool) int {
	if isMuseum {
		return 50 * 60 * 59
	}
	raw, err := os.ReadFile(s.path(".fakeserver-xp"))
	if err != nil {
		return 0
	}
	v, err := strconv.Atoi(strings.TrimSpace(string(raw)))
	if err != nil || v < 0 {
		return 0
	}
	return v
}

func clampHP(v float64) float64 {
	if v < 0.0 {
		return 0.0
	}
	if v > 1.0 {
		return 1.0
	}
	return v
}

func parseIntField(f []string, idx, fallback int) int {
	if idx >= len(f) {
		return fallback
	}
	v, err := strconv.Atoi(strings.TrimSpace(f[idx]))
	if err != nil {
		return fallback
	}
	return v
}

func mergeUniqueCSV(existing []string, raw string) []string {
	seen := make(map[string]bool, len(existing))
	for _, x := range existing {
		seen[x] = true
	}
	out := existing
	for _, part := range strings.Split(raw, ",") {
		if part != "" && !seen[part] {
			seen[part] = true
			out = append(out, part)
		}
	}
	return out
}

func mergeUniqueSemi(existing []string, raw string) []string {
	seen := make(map[string]bool, len(existing))
	for _, x := range existing {
		seen[x] = true
	}
	out := existing
	for _, part := range strings.Split(raw, ";") {
		if part != "" && !seen[part] {
			seen[part] = true
			out = append(out, part)
		}
	}
	return out
}
