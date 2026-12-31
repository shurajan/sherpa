import { useEffect, useState } from "react";
import { useT, type Key } from "../../i18n";
import Notice from "../../shared/Notice";
import { fetchAuthInfo, LOGIN_URL } from "./api";

/** Почему человек снова видит экран входа. */
export type LoginReason = "failed" | "expired";

const REASON: Record<LoginReason, { text: Key; kind: "error" | "warning" }> = {
  failed: { text: "login.failed", kind: "error" },
  expired: { text: "login.expired", kind: "warning" },
};

/**
 * Экран входа: одна карточка и одна кнопка. Сам вход идёт на сервисе входа организации —
 * кнопка отправляет туда; паролей Sherpa не спрашивает.
 */
export default function LoginScreen({ reason, error }: { reason: LoginReason | null; error: string | null }) {
  const t = useT();
  const [mock, setMock] = useState(false);

  useEffect(() => {
    fetchAuthInfo()
      .then((info) => setMock(info.mock))
      .catch(() => undefined); // сервер недоступен — об этом скажет сообщение выше
  }, []);

  return (
    <main className="login">
      <div className="login-card">
        <h1 className="brand-name">Sherpa</h1>
        <p>{t("login.text")}</p>
        {error && <Notice>{t("app.server_down", { error })}</Notice>}
        {reason && <Notice kind={REASON[reason].kind}>{t(REASON[reason].text)}</Notice>}
        <a className="btn btn-primary" href={LOGIN_URL}>
          {t("login.button")}
        </a>
        {mock && <p className="login-note">{t("login.mock")}</p>}
      </div>
    </main>
  );
}
