package store

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

type Session struct {
	Fingerprint string
	Stoken      string
	UID         string
	Name        string
}

var nicknamePrefixes = []string{
	"Iron", "Cyber", "Prime", "Spark", "Nitro", "Blaze", "Volt", "Apex",
	"Titan", "Nova", "Storm", "Steel", "Laser", "Omega", "Ultra", "Turbo",
}

var nicknameSuffixes = []string{
	"Fang", "Wing", "Core", "Claw", "Bolt", "Guard", "Strike", "Pulse",
	"Forge", "Blade", "Shield", "Spark", "Drive", "Wave", "Beam", "Edge",
}

func RandomNickname() string {
	var b [3]byte
	_, _ = rand.Read(b[:])
	p := nicknamePrefixes[int(b[0])%len(nicknamePrefixes)]
	s := nicknameSuffixes[int(b[1])%len(nicknameSuffixes)]
	n := int(b[2])%90 + 10
	return fmt.Sprintf("%s%s%d", p, s, n)
}

func randomToken() string {
	var b [12]byte
	_, _ = rand.Read(b[:])
	return "offline-" + hex.EncodeToString(b[:])
}

func RosterSafe(s string) string {
	var out strings.Builder
	for _, r := range s {
		if (r >= 'a' && r <= 'z') || (r >= 'A' && r <= 'Z') || (r >= '0' && r <= '9') || r == '-' || r == '_' {
			out.WriteRune(r)
		}
	}
	return out.String()
}

func CleanNickname(raw string) string {
	s := strings.TrimSpace(raw)
	n := utf8.RuneCountInString(s)
	if n < 2 || n > 15 {
		return ""
	}
	for _, r := range s {
		if !(unicode.IsLetter(r) || unicode.IsDigit(r) || r == '-' || r == '_') {
			return ""
		}
	}
	return s
}

func (s *Store) LoadSessions() []Session {
	lines, _ := s.readLines(".fakeserver-sessions")
	out := make([]Session, 0, len(lines))
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) < 4 {
			continue
		}
		out = append(out, Session{
			Fingerprint: f[0],
			Stoken:      f[1],
			UID:         f[2],
			Name:        f[3],
		})
	}
	return out
}

func (s *Store) saveSessions(sessions []Session) {
	p := s.path(".fakeserver-sessions")
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	var sb strings.Builder
	for _, sess := range sessions {
		sb.WriteString(sess.Fingerprint)
		sb.WriteByte('|')
		sb.WriteString(sess.Stoken)
		sb.WriteByte('|')
		sb.WriteString(sess.UID)
		sb.WriteByte('|')
		sb.WriteString(sess.Name)
		sb.WriteByte('\n')
	}
	_ = os.WriteFile(p, []byte(sb.String()), 0o644)
}

func (s *Store) EnsureSession(fingerprint, defaultName string) Session {
	fp := RosterSafe(fingerprint)
	if fp == "" {
		fp = "local"
	}
	sessions := s.LoadSessions()
	for _, sess := range sessions {
		if sess.Fingerprint == fp {
			return sess
		}
	}
	sess := Session{
		Fingerprint: fp,
		Stoken:      randomToken(),
		UID:         "1000000000001",
		Name:        defaultName,
	}
	sessions = append(sessions, sess)
	s.saveSessions(sessions)
	return sess
}

func (s *Store) SessionForToken(stoken string) Session {
	sessions := s.LoadSessions()
	if stoken != "" {
		for _, sess := range sessions {
			if sess.Stoken == stoken {
				return sess
			}
		}
	}
	if len(sessions) > 0 {
		return sessions[0]
	}
	return Session{Fingerprint: "local", Stoken: "", UID: "1000000000001", Name: "Commander"}
}

func (s *Store) SetSessionName(stoken, name string) Session {
	sessions := s.LoadSessions()
	var updated Session
	found := false
	for i := range sessions {
		if sessions[i].Stoken == stoken || (stoken == "" && i == 0) {
			sessions[i].Name = name
			updated = sessions[i]
			found = true
			break
		}
	}
	if found {
		s.saveSessions(sessions)
		return updated
	}
	return Session{Fingerprint: "local", Stoken: stoken, UID: "1000000000001", Name: name}
}

func (s *Store) writeTeamFile(name string, team []string) {
	p := s.path(name)
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	_ = os.WriteFile(p, []byte(strings.Join(team, "\n")+"\n"), 0o644)
}

func (s *Store) SetSavedQuestTeam(team []string) {
	s.writeTeamFile(".fakeserver-team-quest", team)
}

func (s *Store) SetSavedRaidTeam(team []string) {
	s.writeTeamFile(".fakeserver-team-raid", team)
}

func (s *Store) AddPlayerXP(isMuseum bool, delta int) (before, after int) {
	before = s.PlayerXP(isMuseum)
	after = before + delta
	if after < 0 {
		after = 0
	}
	p := s.path(".fakeserver-xp")
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	_ = os.WriteFile(p, []byte(strconv.Itoa(after)+"\n"), 0o644)
	return before, after
}

func (s *Store) ResetQuestHP() {
	p := s.path(".fakeserver-hp")
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	_ = os.WriteFile(p, []byte(""), 0o644)
}

func (s *Store) SetQuestEnemyHP(qid string, x, y int, hp float64) {
	posKey := fmt.Sprintf("%d,%d", x, y)
	lines, _ := s.readLines(".fakeserver-hp")
	out := make([]string, 0, len(lines)+1)
	for _, line := range lines {
		f := strings.Split(line, "|")
		if len(f) >= 4 && f[0] == "E" && f[1] == qid && f[2] == posKey {
			continue
		}
		out = append(out, line)
	}
	if hp < 0.999 && hp > 0.0 {
		clamped := math.Max(0.0, math.Min(1.0, hp))
		out = append(out, fmt.Sprintf("E|%s|%s|%g", qid, posKey, clamped))
	}
	p := s.path(".fakeserver-hp")
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	content := ""
	if len(out) > 0 {
		content = strings.Join(out, "\n") + "\n"
	}
	_ = os.WriteFile(p, []byte(content), 0o644)
}

func (s *Store) WinCount() int {
	lines, _ := s.readLines(".fakeserver-wins")
	if len(lines) > 0 {
		if n, err := strconv.Atoi(strings.TrimSpace(lines[0])); err == nil && n >= 0 {
			return n
		}
	}
	return 0
}

func (s *Store) IncWinCount() int {
	n := s.WinCount() + 1
	p := s.path(".fakeserver-wins")
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	_ = os.WriteFile(p, []byte(strconv.Itoa(n)+"\n"), 0o644)
	return n
}

func (s *Store) LoadAlliance() map[string]any {
	if obj, ok := readJSONObjectWithBak(s.path(".fakeserver-alliance.json")); ok {
		return obj
	}
	return map[string]any{}
}

func (s *Store) SaveAlliance(obj map[string]any) error {
	return writeJSONObjectWithBak(s.path(".fakeserver-alliance.json"), obj)
}

func (s *Store) LoadAvE() map[string]any {
	if obj, ok := readJSONObjectWithBak(s.path(".fakeserver-ave.json")); ok {
		return obj
	}
	return map[string]any{}
}

func (s *Store) SaveAvE(obj map[string]any) error {
	return writeJSONObjectWithBak(s.path(".fakeserver-ave.json"), obj)
}

func (s *Store) LoadCompletedTutorials() []string {
	lines, ok := s.readLines(".fakeserver-tutorials")
	if !ok {
		return nil
	}
	out := make([]string, 0, len(lines))
	seen := map[string]bool{}
	for _, ln := range lines {
		t := strings.TrimSpace(ln)
		if t == "" || seen[t] {
			continue
		}
		seen[t] = true
		out = append(out, t)
	}
	return out
}

func (s *Store) MarkTutorialCompleted(tid string) {
	tid = strings.TrimSpace(tid)
	if tid == "" {
		return
	}
	existing := s.LoadCompletedTutorials()
	for _, x := range existing {
		if x == tid {
			return
		}
	}
	existing = append(existing, tid)
	p := s.path(".fakeserver-tutorials")
	_ = os.MkdirAll(filepath.Dir(p), 0o755)
	_ = os.WriteFile(p, []byte(strings.Join(existing, "\n")+"\n"), 0o644)
}
