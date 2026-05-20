import { FormEvent, ReactNode, useEffect, useMemo, useState } from "react";
import {
  CalendarDays,
  Clock,
  DoorOpen,
  Link,
  Lock,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  Unlock,
  UserRound,
  UsersRound
} from "lucide-react";

type Student = {
  id: number;
  name: string;
  notes: string;
};

type Staff = {
  id: number;
  name: string;
  notes: string;
};

type Room = {
  id: number;
  name: string;
};

type AvailabilityWindow = {
  id: number;
  owner_type: "student" | "staff";
  owner_id: number;
  weekday: number;
  start_time: string;
  end_time: string;
};

type Requirement = {
  id: number;
  student_id: number;
  staff_id: number;
  room_id: number;
  weekly_count: number;
  chain_group: string | null;
  chain_order: number | null;
  notes: string;
  student_name: string;
  staff_name: string;
  room_name: string;
};

type GeneratedSession = {
  id: number;
  requirement_id: number;
  occurrence_index: number;
  weekday: number;
  start_time: string;
  end_time: string;
  locked: boolean;
  student_id: number;
  student_name: string;
  staff_id: number;
  staff_name: string;
  room_id: number;
  room_name: string;
  chain_group: string | null;
  chain_order: number | null;
};

type UnscheduledSession = {
  id: number;
  requirement_id: number;
  occurrence_index: number;
  reason: string;
  student_name: string;
  staff_name: string;
  room_name: string;
  chain_group: string | null;
  chain_order: number | null;
};

type Schedule = {
  sessions: GeneratedSession[];
  unscheduled: UnscheduledSession[];
};

type Tab = "setup" | "availability" | "requirements" | "schedule";

const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const emptySchedule: Schedule = { sessions: [], unscheduled: [] };

async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers
    },
    ...options
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export default function App() {
  const [students, setStudents] = useState<Student[]>([]);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [availability, setAvailability] = useState<AvailabilityWindow[]>([]);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [schedule, setSchedule] = useState<Schedule>(emptySchedule);
  const [tab, setTab] = useState<Tab>("setup");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [studentForm, setStudentForm] = useState({ name: "", notes: "" });
  const [staffForm, setStaffForm] = useState({ name: "", notes: "" });
  const [roomForm, setRoomForm] = useState({ name: "" });
  const [availabilityForm, setAvailabilityForm] = useState({
    owner_type: "student" as "student" | "staff",
    owner_id: "",
    weekday: "0",
    start_time: "09:00",
    end_time: "18:20"
  });
  const [requirementForm, setRequirementForm] = useState({
    student_id: "",
    staff_id: "",
    room_id: "",
    weekly_count: "1",
    chain_group: "",
    chain_order: "",
    notes: ""
  });

  useEffect(() => {
    void loadAll();
  }, []);

  const ownerOptions = availabilityForm.owner_type === "student" ? students : staff;
  const studentMap = useMemo(() => new Map(students.map((item) => [item.id, item.name])), [students]);
  const staffMap = useMemo(() => new Map(staff.map((item) => [item.id, item.name])), [staff]);

  async function loadAll() {
    await run(async () => {
      const [nextStudents, nextStaff, nextRooms, nextAvailability, nextRequirements, nextSchedule] =
        await Promise.all([
          api<Student[]>("/api/students"),
          api<Staff[]>("/api/staff"),
          api<Room[]>("/api/rooms"),
          api<AvailabilityWindow[]>("/api/availability"),
          api<Requirement[]>("/api/requirements"),
          api<Schedule>("/api/schedule")
        ]);
      setStudents(nextStudents);
      setStaff(nextStaff);
      setRooms(nextRooms);
      setAvailability(nextAvailability);
      setRequirements(nextRequirements);
      setSchedule(nextSchedule);
    });
  }

  async function run(action: () => Promise<void>) {
    setLoading(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error");
    } finally {
      setLoading(false);
    }
  }

  async function submitStudent(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await api<Student>("/api/students", { method: "POST", body: JSON.stringify(studentForm) });
      setStudentForm({ name: "", notes: "" });
      setStudents(await api<Student[]>("/api/students"));
    });
  }

  async function submitStaff(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await api<Staff>("/api/staff", { method: "POST", body: JSON.stringify(staffForm) });
      setStaffForm({ name: "", notes: "" });
      setStaff(await api<Staff[]>("/api/staff"));
    });
  }

  async function submitRoom(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await api<Room>("/api/rooms", { method: "POST", body: JSON.stringify(roomForm) });
      setRoomForm({ name: "" });
      setRooms(await api<Room[]>("/api/rooms"));
    });
  }

  async function submitAvailability(event: FormEvent) {
    event.preventDefault();
    if (!availabilityForm.owner_id) {
      setError("Choose a student or staff member first.");
      return;
    }
    await run(async () => {
      await api<AvailabilityWindow>("/api/availability", {
        method: "POST",
        body: JSON.stringify({
          ...availabilityForm,
          owner_id: Number(availabilityForm.owner_id),
          weekday: Number(availabilityForm.weekday)
        })
      });
      setAvailability(await api<AvailabilityWindow[]>("/api/availability"));
    });
  }

  async function submitRequirement(event: FormEvent) {
    event.preventDefault();
    if (!requirementForm.student_id || !requirementForm.staff_id || !requirementForm.room_id) {
      setError("Choose student, staff, and room first.");
      return;
    }
    await run(async () => {
      await api<Requirement>("/api/requirements", {
        method: "POST",
        body: JSON.stringify({
          student_id: Number(requirementForm.student_id),
          staff_id: Number(requirementForm.staff_id),
          room_id: Number(requirementForm.room_id),
          weekly_count: Number(requirementForm.weekly_count),
          chain_group: requirementForm.chain_group || null,
          chain_order: requirementForm.chain_order ? Number(requirementForm.chain_order) : null,
          notes: requirementForm.notes
        })
      });
      setRequirementForm({
        student_id: "",
        staff_id: "",
        room_id: "",
        weekly_count: "1",
        chain_group: "",
        chain_order: "",
        notes: ""
      });
      setRequirements(await api<Requirement[]>("/api/requirements"));
    });
  }

  async function deleteItem(path: string, reload: () => Promise<void>) {
    await run(async () => {
      await api<void>(path, { method: "DELETE" });
      await reload();
      setSchedule(await api<Schedule>("/api/schedule"));
    });
  }

  async function generate() {
    await run(async () => {
      setSchedule(await api<Schedule>("/api/generate", { method: "POST" }));
      setTab("schedule");
    });
  }

  async function toggleLock(session: GeneratedSession) {
    await run(async () => {
      setSchedule(
        await api<Schedule>(`/api/sessions/${session.id}/${session.locked ? "unlock" : "lock"}`, {
          method: "POST"
        })
      );
    });
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">Local Scheduler</p>
          <h1>Weekly centre timetable</h1>
        </div>
        <div className="topbar-actions">
          <button className="secondary" onClick={() => void loadAll()} disabled={loading}>
            <RefreshCw size={16} />
            Refresh
          </button>
          <button className="primary" onClick={() => void generate()} disabled={loading}>
            <Play size={16} />
            Generate
          </button>
        </div>
      </header>

      {error ? <div className="error-banner">{error}</div> : null}

      <nav className="tabs" aria-label="Sections">
        <TabButton active={tab === "setup"} onClick={() => setTab("setup")} icon={<UsersRound size={16} />} label="Setup" />
        <TabButton active={tab === "availability"} onClick={() => setTab("availability")} icon={<Clock size={16} />} label="Availability" />
        <TabButton active={tab === "requirements"} onClick={() => setTab("requirements")} icon={<Link size={16} />} label="Sessions" />
        <TabButton active={tab === "schedule"} onClick={() => setTab("schedule")} icon={<CalendarDays size={16} />} label="Schedule" />
      </nav>

      {tab === "setup" ? (
        <section className="three-column">
          <EntityPanel
            title="Students"
            icon={<UserRound size={18} />}
            onSubmit={submitStudent}
            name={studentForm.name}
            notes={studentForm.notes}
            setName={(value) => setStudentForm((current) => ({ ...current, name: value }))}
            setNotes={(value) => setStudentForm((current) => ({ ...current, notes: value }))}
            items={students}
            onDelete={(id) => deleteItem(`/api/students/${id}`, async () => setStudents(await api<Student[]>("/api/students")))}
          />
          <EntityPanel
            title="Staff"
            icon={<UsersRound size={18} />}
            onSubmit={submitStaff}
            name={staffForm.name}
            notes={staffForm.notes}
            setName={(value) => setStaffForm((current) => ({ ...current, name: value }))}
            setNotes={(value) => setStaffForm((current) => ({ ...current, notes: value }))}
            items={staff}
            onDelete={(id) => deleteItem(`/api/staff/${id}`, async () => setStaff(await api<Staff[]>("/api/staff")))}
          />
          <section className="panel">
            <PanelTitle icon={<DoorOpen size={18} />} title="Rooms" />
            <form className="form-grid" onSubmit={submitRoom}>
              <label>
                Name
                <input value={roomForm.name} onChange={(event) => setRoomForm({ name: event.target.value })} required />
              </label>
              <button className="primary" type="submit" disabled={loading}>
                <Plus size={16} />
                Add room
              </button>
            </form>
            <div className="list">
              {rooms.map((room) => (
                <ListRow
                  key={room.id}
                  title={room.name}
                  onDelete={() => deleteItem(`/api/rooms/${room.id}`, async () => setRooms(await api<Room[]>("/api/rooms")))}
                />
              ))}
            </div>
          </section>
        </section>
      ) : null}

      {tab === "availability" ? (
        <section className="two-column wide-left">
          <section className="panel">
            <PanelTitle icon={<Clock size={18} />} title="Availability windows" />
            <form className="form-grid compact" onSubmit={submitAvailability}>
              <label>
                Type
                <select
                  value={availabilityForm.owner_type}
                  onChange={(event) =>
                    setAvailabilityForm((current) => ({
                      ...current,
                      owner_type: event.target.value as "student" | "staff",
                      owner_id: ""
                    }))
                  }
                >
                  <option value="student">Student</option>
                  <option value="staff">Staff</option>
                </select>
              </label>
              <label>
                Person
                <select
                  value={availabilityForm.owner_id}
                  onChange={(event) => setAvailabilityForm((current) => ({ ...current, owner_id: event.target.value }))}
                  required
                >
                  <option value="">Choose</option>
                  {ownerOptions.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Day
                <select
                  value={availabilityForm.weekday}
                  onChange={(event) => setAvailabilityForm((current) => ({ ...current, weekday: event.target.value }))}
                >
                  {days.map((day, index) => (
                    <option key={day} value={index}>
                      {day}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                From
                <input
                  type="time"
                  value={availabilityForm.start_time}
                  onChange={(event) => setAvailabilityForm((current) => ({ ...current, start_time: event.target.value }))}
                />
              </label>
              <label>
                To
                <input
                  type="time"
                  value={availabilityForm.end_time}
                  onChange={(event) => setAvailabilityForm((current) => ({ ...current, end_time: event.target.value }))}
                />
              </label>
              <button className="primary" type="submit" disabled={loading}>
                <Plus size={16} />
                Add window
              </button>
            </form>
          </section>
          <section className="panel">
            <PanelTitle icon={<CalendarDays size={18} />} title="Current windows" />
            <div className="list dense">
              {availability.map((window) => (
                <ListRow
                  key={window.id}
                  title={`${window.owner_type === "student" ? studentMap.get(window.owner_id) : staffMap.get(window.owner_id)} - ${
                    days[window.weekday]
                  } ${window.start_time}-${window.end_time}`}
                  meta={window.owner_type}
                  onDelete={() =>
                    deleteItem(`/api/availability/${window.id}`, async () =>
                      setAvailability(await api<AvailabilityWindow[]>("/api/availability"))
                    )
                  }
                />
              ))}
            </div>
          </section>
        </section>
      ) : null}

      {tab === "requirements" ? (
        <section className="two-column wide-left">
          <section className="panel">
            <PanelTitle icon={<Link size={18} />} title="Session requirements" />
            <form className="form-grid compact" onSubmit={submitRequirement}>
              <label>
                Student
                <select
                  value={requirementForm.student_id}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, student_id: event.target.value }))}
                  required
                >
                  <option value="">Choose</option>
                  {students.map((student) => (
                    <option key={student.id} value={student.id}>
                      {student.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Staff
                <select
                  value={requirementForm.staff_id}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, staff_id: event.target.value }))}
                  required
                >
                  <option value="">Choose</option>
                  {staff.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Room
                <select
                  value={requirementForm.room_id}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, room_id: event.target.value }))}
                  required
                >
                  <option value="">Choose</option>
                  {rooms.map((room) => (
                    <option key={room.id} value={room.id}>
                      {room.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Weekly count
                <input
                  min="1"
                  type="number"
                  value={requirementForm.weekly_count}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, weekly_count: event.target.value }))}
                />
              </label>
              <label>
                Chain group
                <input
                  value={requirementForm.chain_group}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, chain_group: event.target.value }))}
                  placeholder="optional"
                />
              </label>
              <label>
                Chain order
                <input
                  min="1"
                  type="number"
                  value={requirementForm.chain_order}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, chain_order: event.target.value }))}
                  placeholder="optional"
                />
              </label>
              <label className="span-two">
                Notes
                <input
                  value={requirementForm.notes}
                  onChange={(event) => setRequirementForm((current) => ({ ...current, notes: event.target.value }))}
                />
              </label>
              <button className="primary" type="submit" disabled={loading}>
                <Plus size={16} />
                Add session
              </button>
            </form>
          </section>
          <section className="panel">
            <PanelTitle icon={<UsersRound size={18} />} title="Required sessions" />
            <div className="list dense">
              {requirements.map((requirement) => (
                <ListRow
                  key={requirement.id}
                  title={`${requirement.student_name} with ${requirement.staff_name}`}
                  meta={`${requirement.room_name} / ${requirement.weekly_count}x${
                    requirement.chain_group ? ` / chain ${requirement.chain_group}:${requirement.chain_order}` : ""
                  }`}
                  onDelete={() =>
                    deleteItem(`/api/requirements/${requirement.id}`, async () =>
                      setRequirements(await api<Requirement[]>("/api/requirements"))
                    )
                  }
                />
              ))}
            </div>
          </section>
        </section>
      ) : null}

      {tab === "schedule" ? <ScheduleView schedule={schedule} onGenerate={generate} onToggleLock={toggleLock} loading={loading} /> : null}
    </main>
  );
}

function EntityPanel(props: {
  title: string;
  icon: ReactNode;
  onSubmit: (event: FormEvent) => void;
  name: string;
  notes: string;
  setName: (value: string) => void;
  setNotes: (value: string) => void;
  items: Array<{ id: number; name: string; notes?: string }>;
  onDelete: (id: number) => void;
}) {
  return (
    <section className="panel">
      <PanelTitle icon={props.icon} title={props.title} />
      <form className="form-grid" onSubmit={props.onSubmit}>
        <label>
          Name
          <input value={props.name} onChange={(event) => props.setName(event.target.value)} required />
        </label>
        <label>
          Notes
          <input value={props.notes} onChange={(event) => props.setNotes(event.target.value)} />
        </label>
        <button className="primary" type="submit">
          <Plus size={16} />
          Add
        </button>
      </form>
      <div className="list">
        {props.items.map((item) => (
          <ListRow key={item.id} title={item.name} meta={item.notes} onDelete={() => props.onDelete(item.id)} />
        ))}
      </div>
    </section>
  );
}

function ScheduleView(props: {
  schedule: Schedule;
  loading: boolean;
  onGenerate: () => Promise<void>;
  onToggleLock: (session: GeneratedSession) => Promise<void>;
}) {
  const sessionsByDay = days.map((_, weekday) =>
    props.schedule.sessions.filter((session) => session.weekday === weekday)
  );

  return (
    <section className="schedule-layout">
      <div className="schedule-header">
        <div>
          <h2>Generated schedule</h2>
          <p>{props.schedule.sessions.length} scheduled / {props.schedule.unscheduled.length} unscheduled</p>
        </div>
        <button className="primary" onClick={() => void props.onGenerate()} disabled={props.loading}>
          <Play size={16} />
          Generate
        </button>
      </div>

      <div className="week-grid">
        {sessionsByDay.map((items, index) => (
          <section className="day-column" key={days[index]}>
            <h3>{days[index]}</h3>
            {items.length === 0 ? <p className="empty">No sessions</p> : null}
            {items.map((session) => (
              <article className={`session-card ${session.locked ? "locked" : ""}`} key={session.id}>
                <div className="session-time">
                  <span>{session.start_time}</span>
                  <small>{session.end_time}</small>
                </div>
                <div className="session-body">
                  <strong>{session.student_name}</strong>
                  <span>{session.staff_name}</span>
                  <span>{session.room_name}</span>
                  {session.chain_group ? <em>Chain {session.chain_group}:{session.chain_order}</em> : null}
                </div>
                <button
                  className="icon-button"
                  onClick={() => void props.onToggleLock(session)}
                  title={session.locked ? "Unlock session" : "Lock session"}
                  aria-label={session.locked ? "Unlock session" : "Lock session"}
                >
                  {session.locked ? <Lock size={16} /> : <Unlock size={16} />}
                </button>
              </article>
            ))}
          </section>
        ))}
      </div>

      <section className="panel">
        <PanelTitle icon={<Clock size={18} />} title="Unscheduled" />
        {props.schedule.unscheduled.length === 0 ? <p className="empty">No unscheduled sessions</p> : null}
        <div className="list dense">
          {props.schedule.unscheduled.map((item) => (
            <div className="unscheduled-row" key={item.id}>
              <strong>{item.student_name}</strong>
              <span>{item.staff_name} / {item.room_name}</span>
              <mark>{item.reason}</mark>
            </div>
          ))}
        </div>
      </section>
    </section>
  );
}

function PanelTitle(props: { icon: ReactNode; title: string }) {
  return (
    <div className="panel-title">
      {props.icon}
      <h2>{props.title}</h2>
    </div>
  );
}

function TabButton(props: { active: boolean; onClick: () => void; icon: ReactNode; label: string }) {
  return (
    <button className={props.active ? "tab active" : "tab"} onClick={props.onClick}>
      {props.icon}
      {props.label}
    </button>
  );
}

function ListRow(props: { title: string; meta?: string | null; onDelete: () => void }) {
  return (
    <div className="list-row">
      <div>
        <strong>{props.title}</strong>
        {props.meta ? <span>{props.meta}</span> : null}
      </div>
      <button className="icon-button danger" onClick={() => void props.onDelete()} title="Delete" aria-label="Delete">
        <Trash2 size={16} />
      </button>
    </div>
  );
}
