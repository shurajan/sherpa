import { useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu from "../../shared/Menu";
import Notice from "../../shared/Notice";
import Segmented from "../../shared/Segmented";
import type { ProjectInfo, Role } from "../projects/api";
import { addPerson, changeRole, removePerson, type Member } from "./api";
import PersonPicker, { type Picked } from "./PersonPicker";

/** Что человек собирается сделать с собой: это отнимает у него права, и вернуть их сам он не сможет. */
type Parting = { member: Member; action: "leave" | "step_down" };

/**
 * Люди проекта: владельцы и названные пользователи. Любой владелец добавляет человека, меняет роль
 * и убирает его. Последнего владельца нельзя ни убрать, ни сделать пользователем.
 */
export default function People({
  project,
  members,
  onChanged,
}: {
  project: ProjectInfo;
  members: Member[];
  /** Состав изменился; me — изменение коснулось самого человека: его роль или доступ могли пропасть. */
  onChanged: (members: Member[], me: boolean) => void;
}) {
  const t = useT();
  const [role, setRole] = useState<Role>("user");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [parting, setParting] = useState<Parting | null>(null);

  // Приглашённый, который ещё не входил, проектом распоряжаться не может: владельцем он не считается
  const owners = members.filter((m) => m.role === "owner" && !m.pending).length;

  async function change(action: () => Promise<Member[]>, me: boolean): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      onChanged(await action(), me);
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    } finally {
      setBusy(false);
    }
  }

  const add = (who: Picked) => change(() => addPerson(project.id, who, role), false);

  /** Подтверждение показывает ошибку само: рядом с кнопкой. */
  async function part({ member, action }: Parting) {
    const next =
      action === "leave" ? await removePerson(project.id, member.id) : await changeRole(project.id, member.id, "user");
    setParting(null);
    onChanged(next, true);
  }

  return (
    <>
      <div className="people-add">
        <PersonPicker disabled={busy} exclude={members.flatMap((m) => m.user_id ?? [])} onPick={add} />
        <Segmented
          label={t("access.role")}
          name={`role-${project.id}`}
          options={[
            { value: "user", label: t("role.user") },
            { value: "owner", label: t("role.owner") },
          ]}
          value={role}
          onChange={setRole}
        />
      </div>
      {error && <Notice className="docs-notice">{error}</Notice>}
      <ul className="people">
        {members.map((m) => {
          const last = m.role === "owner" && !m.pending && owners <= 1;
          const title = m.name ?? m.email ?? "";
          return (
            <li key={m.id} className="people-row">
              <div className="people-who">
                <span className="people-name">{title}</span>
                <span className="people-meta">
                  {[
                    m.name ? m.email : null,
                    t(m.role === "owner" ? "role.owner" : "role.user"),
                    m.me ? t("access.people.me") : null,
                    m.pending ? t("access.people.pending") : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </div>
              <Menu
                label={t("access.people.actions", { name: title })}
                triggerClassName="icon-btn"
                trigger={<Icon name="dots" />}
                placement="bottom-end"
                disabled={busy}
                items={[
                  m.role === "owner"
                    ? {
                        key: "role",
                        label: t("access.people.make_user"),
                        hint: last ? t("access.people.last_owner") : undefined,
                        disabled: last,
                        onSelect: () =>
                          m.me
                            ? setParting({ member: m, action: "step_down" })
                            : void change(() => changeRole(project.id, m.id, "user"), false),
                      }
                    : {
                        key: "role",
                        label: t("access.people.make_owner"),
                        onSelect: () => void change(() => changeRole(project.id, m.id, "owner"), false),
                      },
                  {
                    key: "remove",
                    label: t(m.me ? "access.people.leave" : "access.people.remove"),
                    hint: last ? t("access.people.last_owner") : undefined,
                    disabled: last,
                    danger: true,
                    onSelect: () =>
                      m.me
                        ? setParting({ member: m, action: "leave" })
                        : void change(() => removePerson(project.id, m.id), false),
                  },
                ]}
              />
              {parting?.member.id === m.id && (
                <Confirm
                  className="people-confirm"
                  confirmLabel={t(parting.action === "leave" ? "access.people.leave_do" : "access.people.step_down_do")}
                  onConfirm={() => part(parting)}
                  onCancel={() => setParting(null)}
                >
                  {t(parting.action === "leave" ? "access.people.leave_confirm" : "access.people.step_down_confirm", {
                    name: project.name,
                  })}
                </Confirm>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}
