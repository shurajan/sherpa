import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { errorText, watchUnauthorized } from "../../api/http";
import { fetchMe, signOut, type User } from "./api";
import LoginScreen, { type LoginReason } from "./LoginScreen";

/** Чьё состояние интерфейса лежит в браузере: вкладки и открытые диалоги — у каждого пользователя свои. */
const USER_KEY = "sherpa.user";
/** Ключи, которые принадлежат пользователю, а не браузеру. Тема, язык и вид боковой панели остаются. */
const PERSONAL = ["sherpa.tabs", "sherpa.project", "sherpa.catalog"];
const PERSONAL_PREFIX = "sherpa.conversation.";

/** В этом браузере вошёл другой человек: вкладки и диалоги прежнего ему не показываются. */
function keepOnlyOwnState(user: User): void {
  if (localStorage.getItem(USER_KEY) === String(user.id)) return;
  for (const key of Object.keys(localStorage)) {
    if (PERSONAL.includes(key) || key.startsWith(PERSONAL_PREFIX)) localStorage.removeItem(key);
  }
  localStorage.setItem(USER_KEY, String(user.id));
}

type State =
  | { status: "loading" }
  | { status: "out"; reason: LoginReason | null; error: string | null }
  | { status: "in"; user: User };

const AuthContext = createContext<{ user: User; signOut: () => Promise<void> } | null>(null);

/** Кто вошёл и как выйти. Доступно всему, что внутри AuthGate. */
export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth outside AuthGate");
  return auth;
}

/**
 * Без входа приложение недоступно: вместо него показывается экран входа.
 * Сессию ведёт сервер; здесь известно только, кто вошёл. Когда сессия кончается посреди работы,
 * любой запрос получает отказ — и экран входа появляется снова.
 */
export default function AuthGate({ children }: { children: ReactNode }) {
  // Сервер возвращает сюда с ?login=failed, когда вход не удался
  const [failed] = useState(() => new URLSearchParams(window.location.search).get("login") === "failed");
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    if (failed) window.history.replaceState(null, "", window.location.pathname);
    let stale = false;
    fetchMe()
      .then((user) => {
        if (stale) return;
        if (user) keepOnlyOwnState(user);
        setState(user ? { status: "in", user } : { status: "out", reason: failed ? "failed" : null, error: null });
      })
      .catch((e) => !stale && setState({ status: "out", reason: null, error: errorText(e) }));
    return () => {
      stale = true;
    };
  }, [failed]);

  const signedIn = state.status === "in";
  useEffect(() => {
    if (!signedIn) return;
    return watchUnauthorized(() => setState({ status: "out", reason: "expired", error: null }));
  }, [signedIn]);

  if (state.status === "loading") return null;
  if (state.status === "out") return <LoginScreen reason={state.reason} error={state.error} />;

  async function leave() {
    await signOut();
    setState({ status: "out", reason: null, error: null });
  }

  return <AuthContext.Provider value={{ user: state.user, signOut: leave }}>{children}</AuthContext.Provider>;
}
