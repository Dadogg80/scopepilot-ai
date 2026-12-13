/** The interview guide for a customer meeting (FR-MTG-002). The only source: the UI and the downloads read it. */
export type Lang = "en" | "no";
export const LANGS: readonly (readonly [Lang, string])[] = [["en", "English"], ["no", "Norsk"]];

type Text = Record<Lang, string>;
export type Question = {
  id: string;
  text: Text;
  /** The Scope & Requirements Agent always asks about this when the transcript does not answer it. */
  sizing?: boolean;
};
export type Theme = { id: string; title: Text; questions: Question[] };

export const DISCOVERY: Theme[] = [
  {
    id: "goals",
    title: { en: "Goals and value", no: "Mål og verdi" },
    questions: [
      { id: "goals-1", text: { en: "What problem should this project solve, and for whom?", no: "Hvilket problem skal prosjektet løse, og for hvem?" } },
      { id: "goals-2", text: { en: "What does success look like, and how will you measure it?", no: "Hvordan ser suksess ut, og hvordan skal den måles?" } },
      { id: "goals-3", text: { en: "What happens if nothing is built?", no: "Hva skjer hvis ingenting blir bygget?" } },
    ],
  },
  {
    id: "functional",
    title: { en: "What it must do", no: "Hva løsningen må gjøre" },
    questions: [
      { id: "functional-1", text: { en: "Who will use it, and what must each type of user be able to do?", no: "Hvem skal bruke den, og hva må hver type bruker kunne gjøre?" } },
      { id: "functional-2", text: { en: "Which features are must-have, and which are nice to have?", no: "Hvilke funksjoner er et must, og hvilke er ønskelige?" } },
      { id: "functional-3", text: { en: "Must it produce reports, notifications or documents?", no: "Må den lage rapporter, varsler eller dokumenter?" } },
    ],
  },
  {
    id: "systems",
    title: { en: "Existing systems and data", no: "Eksisterende systemer og data" },
    questions: [
      { id: "systems-1", text: { en: "Which systems do you use for this work today?", no: "Hvilke systemer bruker dere til dette arbeidet i dag?" } },
      { id: "systems-2", text: { en: "Is there data to move, and in what shape and quality?", no: "Finnes det data som skal flyttes, og i hvilken form og kvalitet?" } },
      { id: "systems-3", text: { en: "Who owns and maintains those systems?", no: "Hvem eier og vedlikeholder systemene?" } },
    ],
  },
  {
    id: "technical",
    title: { en: "Technical requirements and integrations", no: "Tekniske krav og integrasjoner" },
    questions: [
      { id: "technical-1", sizing: true, text: { en: "Which external systems must it connect to, for example payment, ERP, CRM or login?", no: "Hvilke eksterne systemer må den kobles til, for eksempel betaling, ERP, CRM eller innlogging?" } },
      { id: "technical-2", text: { en: "Are there requirements for hosting, security, privacy or compliance?", no: "Finnes det krav til hosting, sikkerhet, personvern eller regelverk?" } },
      { id: "technical-3", text: { en: "Which devices, browsers or languages must it support?", no: "Hvilke enheter, nettlesere eller språk må den støtte?" } },
    ],
  },
  {
    id: "scope",
    title: { en: "Scope and later phases", no: "Omfang og senere faser" },
    questions: [
      { id: "scope-1", text: { en: "What is explicitly not part of this project?", no: "Hva er uttrykkelig ikke en del av prosjektet?" } },
      { id: "scope-2", text: { en: "What should wait for a later phase, such as version 2? Say it clearly, so that it is not estimated now.", no: "Hva skal vente til en senere fase, for eksempel versjon 2? Si det tydelig, så det ikke blir estimert nå." } },
      { id: "scope-3", text: { en: "What is the smallest first version (MVP) that would already be useful?", no: "Hva er den minste første versjonen (MVP) som allerede ville vært nyttig?" } },
    ],
  },
  {
    id: "volumes",
    title: { en: "Volumes and scale", no: "Volum og skala" },
    questions: [
      { id: "volumes-1", sizing: true, text: { en: "How many users, customers or bookings per month, now and in a year?", no: "Hvor mange brukere, kunder eller bestillinger per måned, nå og om ett år?" } },
      { id: "volumes-2", text: { en: "Are there peak periods or response-time needs?", no: "Finnes det rushperioder eller krav til responstid?" } },
    ],
  },
  {
    id: "timeline",
    title: { en: "Timeline, budget and decisions", no: "Tidsplan, budsjett og beslutninger" },
    questions: [
      { id: "timeline-1", sizing: true, text: { en: "Is there a deadline or a desired end date, and what drives it?", no: "Finnes det en frist eller ønsket sluttdato, og hva er bakgrunnen for den?" } },
      { id: "timeline-2", sizing: true, text: { en: "Is there a budget, or a range you expect?", no: "Finnes det et budsjett, eller en ramme dere forventer?" } },
      { id: "timeline-3", text: { en: "Who decides, and what are the steps to a signed agreement?", no: "Hvem bestemmer, og hva er stegene frem til en signert avtale?" } },
      { id: "timeline-4", text: { en: "How would you like to follow progress and cost?", no: "Hvordan vil dere følge fremdrift og kostnader?" } },
    ],
  },
];

export const QUESTION_COUNT = DISCOVERY.reduce((sum, theme) => sum + theme.questions.length, 0);

/** The whole guide as Markdown, to copy or download. */
export function guideText(lang: Lang, asked: string[] = []): string {
  const title = lang === "no" ? "Intervjuguide for kundemøte" : "Interview guide for a customer meeting";
  const parts = DISCOVERY.map((theme) => {
    const lines = theme.questions.map((q) => `- [${asked.includes(q.id) ? "x" : " "}] ${q.text[lang]}`);
    return `## ${theme.title[lang]}\n\n${lines.join("\n")}`;
  });
  return `# ${title}\n\n${parts.join("\n\n")}\n`;
}
