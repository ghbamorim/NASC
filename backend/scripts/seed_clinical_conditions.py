"""Seed condition categories and the conditions most common in autism.

Each code of each classification is its own row. Guidance texts summarize
public-domain (NIMH, CDC, MedlinePlus) and CC BY 4.0 publications and are written as
reference for the language model. Existing rows (same category slug, or same system
and code) are left untouched, so running the seed again never overwrites an
administrator's edits.
"""

import asyncio
from dataclasses import dataclass

from app.core.dependencies.database import SessionLocal
from app.repositories.clinical_condition import ClinicalConditionRepository
from app.repositories.condition_category import ConditionCategoryRepository
from app.schemas.clinical_condition import (
    ClinicalConditionCreate,
    CodeSystem,
    ConditionCategoryData,
)

CID_10 = CodeSystem.CID_10
CID_11 = CodeSystem.CID_11

CATEGORIES = [
    ConditionCategoryData(slug="neurodevelopmental", name="Neurodesenvolvimento"),
    ConditionCategoryData(slug="disruptive_behavior", name="Comportamento disruptivo"),
    ConditionCategoryData(slug="anxiety", name="Ansiedade"),
    ConditionCategoryData(slug="mood", name="Humor"),
    ConditionCategoryData(slug="neurological", name="Neurológica"),
    ConditionCategoryData(slug="sleep", name="Sono"),
    ConditionCategoryData(slug="feeding", name="Alimentação"),
    ConditionCategoryData(slug="genetic", name="Genética"),
    ConditionCategoryData(slug="other", name="Outra"),
]

NIMH_ASD = (
    "NIMH, Autism Spectrum Disorder, NIH Publication No. 25-MH-8084 (2025), "
    "public domain"
)
NIMH_ADHD = (
    "NIMH, Attention-Deficit/Hyperactivity Disorder: What You Need to Know, "
    "NIH Publication No. 24-MH-8300 (2024), public domain"
)
CDC_ODD = (
    "CDC, Behavior or Conduct Problems in Children (reviewed 2026), public domain; "
    "MedlinePlus, Child Behavior Disorders (NLM), public domain"
)
BCCAMPUS_ID = (
    "Melrose, Dusome, Simpson, Crocker, Athens (2015), Supporting Individuals with "
    "Intellectual Disabilities & Mental Illness: What Caregivers Need to Know, "
    "BCcampus, CC BY 4.0 (https://opentextbc.ca/caregivers/); MedlinePlus, "
    "Developmental Disabilities (NLM), public domain"
)

ASD_GUIDANCE = """\
Condition: autism spectrum disorder, a neurological and developmental condition that
affects how a person interacts, communicates, learns and behaves. Signs usually appear
in the first two years of life. It is a spectrum: each child has a different mix of
characteristics, needs, strengths and challenges, so no single approach fits all.

What caregivers may observe:
- Social communication: little or inconsistent eye contact; slow or no response to
  their name; difficulty with back-and-forth conversation; talking at length about a
  favorite subject; facial expressions or tone that do not match what is said;
  difficulty understanding others' point of view, figures of speech, humor or sarcasm;
  difficulty with imaginative play and making friends.
- Restricted and repetitive behaviors: repeating words or phrases (echolalia); intense,
  lasting interests in specific topics; focus on moving objects or parts of objects;
  becoming upset by small changes in routine; difficulty with transitions.
- Sensory differences: more or less sensitivity than others to light, sound, clothing
  or temperature.
- Sleep problems and irritability are common.
- Frequent strengths: learning details and remembering them for a long time; strong
  visual and auditory learning; ability in math, science, music or art.

Support strategies grounded in the source:
- Treat changes in routine and transitions as likely triggers of distress; help the
  caregiver anticipate and prepare the child for changes.
- Consider sensory causes (noise, light, clothing, temperature) when the child is
  distressed.
- Build on the child's strengths and interests to teach new skills.
- Interventions work best when started early and are often structured and intensive,
  involving caregivers, siblings and family. They may target social, communication
  and language skills, behaviors that interfere with daily life, daily living skills
  and independence.
- Encourage the caregiver to keep records of conversations with health professionals
  and teachers and to keep copies of reports and evaluations; this helps choose
  services and qualify for programs.
- Suggest support groups and local services (health units, schools, community centers,
  autism associations) for information and shared experience.

Boundaries:
- Never diagnose, confirm or rule out autism; screening and diagnosis are done by a
  team of experienced professionals (child neurologist, developmental pediatrician,
  speech therapist, psychologist, psychiatrist, occupational therapist).
- Medication may be prescribed by a health professional for specific symptoms such as
  aggression, irritability, anxiety, attention problems, hyperactivity or self-injury;
  never suggest, change or stop medication.
- When the caregiver is worried about development, encourage talking to the child's
  health professional about screening or evaluation as early as possible.
"""

ADHD_GUIDANCE = """\
Condition: attention-deficit/hyperactivity disorder, a developmental condition marked by
persistent inattention, hyperactivity and impulsivity that begin in childhood (before
age 12), last at least 6 months, appear in two or more settings (home, school,
friends) and interfere with daily life. Presentations: predominantly inattentive,
predominantly hyperactive-impulsive, or combined.

What caregivers may observe:
- Inattention: careless mistakes; difficulty staying focused on tasks, conversations
  or reading; seeming not to listen; not following instructions or finishing tasks;
  difficulty organizing tasks and time; losing things; easily distracted; forgetting
  daily activities.
- Hyperactivity and impulsivity: fidgeting or squirming; leaving the seat when
  expected to stay; running or climbing at inappropriate times; always "on the go";
  difficulty playing quietly; talking excessively; answering before the question ends;
  difficulty waiting; interrupting others.
- In young children hyperactivity and impulsivity are most visible; as school and social
  demands grow, inattention becomes more prominent. Adolescents tend to be restless
  rather than hyperactive and are more prone to risky, impulsive behavior.
- Stress, sleep problems, anxiety, depression and other health conditions can cause
  similar symptoms.

Support strategies grounded in the source:
- Be patient, flexible and understanding; the condition makes some tasks genuinely
  harder, and the child may need different strategies to succeed.
- Use clear, simple, direct language to explain rules and expectations; reward
  expected behavior with consistent praise or rewards (positive reinforcement).
- Offer practical help with tasks such as cleaning and organizing, or simply stay
  present and engaged while the child works, to support focus and motivation.
- Break large tasks into smaller, manageable steps; plan short breaks during tasks that
  require sustained attention.
- Keep a consistent routine; support regular physical activity, regular healthy meals
  and enough sleep, turning off screens about an hour before bedtime.
- Help the child explore different activities to discover talents and build confidence.
- Caregivers play an active role in treatment: parent training, stress management for
  caregivers and support groups are part of effective care.
- School support may include behavior plans, teaching organization and study skills,
  preferential seating, reduced classwork and extra time on tests.

Boundaries:
- Never diagnose; evaluation by a health professional is needed to find the cause of
  the symptoms and the right treatment.
- Medication and psychotherapy are the most effective treatments; medication must be
  prescribed and monitored by a health professional. Never suggest, change or stop
  medication. Supplements and diet changes are not proven treatments.
"""

ODD_GUIDANCE = """\
Condition: oppositional defiant disorder, a disruptive behavior disorder in which a
child acts out persistently, causing serious problems at home, at school or with peers. It
usually starts before age 8, and no later than about age 12. The behavior is more
frequent than in other children of the same age, lasts more than 6 months and harms
daily functioning or relationships with adults and peers.

What caregivers may observe:
- Often angry or losing their temper; frequent tantrums and arguments.
- Often arguing with adults or refusing to follow their rules or requests; consistent
  hostility toward authority figures.
- Often resentful or spiteful; deliberately annoying others or easily annoyed.
- Blaming others for their own mistakes or misbehavior.
- Defiance is usually stronger with people the child knows well, such as family
  members, a regular caregiver or a teacher.

Context:
- All children argue, test limits and act defiant sometimes; this is part of healthy
  development and does not mean the child has the disorder.
- Temporary behavior problems can follow stressful events, such as the birth of a
  sibling, a divorce or a death in the family.
- Some behavior problems, such as not following school rules, may come from learning
  difficulties that need their own support.
- Risk increases with exposure to violence or neglect, harsh or inconsistent parenting,
  and caregivers' own mental health difficulties. Some children with this disorder
  later develop conduct disorder.

Support strategies grounded in the sources:
- Starting treatment early matters; it works best when tailored to the specific child
  and family.
- For younger children, the approach with the strongest evidence is behavior therapy
  training for parents: a therapist helps the caregiver strengthen the parent-child
  relationship and respond effectively to the child's behavior. Encourage the
  caregiver to look for this kind of support.
- Classes or family therapy can help caregivers learn to set and enforce limits.
- For school-age children and teens, combined work involving the child, the family and
  the school is often effective; behavior therapy and talk therapy for the child also
  help.
- Acknowledge that this is hard for the caregiver; avoid blaming them.

Boundaries:
- Never diagnose; a health professional should be consulted first, and a comprehensive
  evaluation by a mental health professional may be needed.
- Warning signs that call for prompt professional help: the child harming or
  threatening themselves, other people or pets; destroying property; serious rule
  breaking. Children with behavior problems are at higher risk of school failure,
  mental health problems and suicide.
- Never suggest, change or stop medication.
"""

ID_GUIDANCE = """\
Condition: intellectual disability, marked by significant limitations both in
intellectual functioning and in adaptive behavior (conceptual, social and practical
skills such as language, reasoning, social judgment, communication and self-care),
originating before age 18. Adaptive behavior matters as much as test scores. It is
usually lifelong; there is often no cure, but early treatment helps the child learn
important skills and make the most of their strengths. Severity ranges from mild to
profound, and it often occurs with other conditions such as autism, Down syndrome,
fragile X syndrome or epilepsy.

What caregivers may observe:
- Slower learning and development than peers; difficulty with daily tasks, language,
  reasoning or social situations.
- Self-injury or aggression. These may be caused by pain, a health problem, stress, a
  psychiatric condition or lack of skills to communicate needs. A behavior that started
  for one reason may continue after that reason is gone.
- Pain that is not reported in words: it may show up only as changes in behavior,
  facial expression, sleep or appetite.

Support strategies grounded in the sources:
- See the child as a person first: use their name, respectful, age-appropriate
  language, and avoid pity or describing them only by the diagnosis.
- Look for what a difficult behavior achieves for the child. Common reasons: escaping
  something unpleasant or too hard, getting something they like (attention, food,
  activities), or creating stimulation when alone. Then offer another way to meet
  that need:
  - offer breaks and teach a simple way to ask for one ("help please", "break
    please", picture cards);
  - give fewer or easier tasks and break larger tasks into smaller steps;
  - make favorite people, objects and activities available before frustration builds;
  - offer sensory activities (seeing, hearing, touching) when the child is alone.
- Before treating a behavior as "bad", rule out pain or illness; ask about recent
  changes in health, medication, sleep or routine.
- Describe behaviors objectively (what happened, when, how often, what came before and
  after) and keep records; this helps professionals.
- Support healthy habits and routine health care: vision and hearing checks, dental
  hygiene and visits, healthy eating.
- If the child has seizures, help identify and reduce triggers and record what
  happened (duration, circumstances, recovery) for the doctor.
- Teach body autonomy and the difference between private and public behaviors with
  simple, concrete language or pictures; children with intellectual disability are
  more vulnerable to abuse.
- Therapies (speech, occupational, physical), special teaching methods and
  psychological counseling can help; encourage early and continued support.

Boundaries:
- Never diagnose or estimate the child's level; diagnosis requires professional
  assessment of intellectual and adaptive functioning.
- Seek medical help immediately for a first seizure or a seizure that differs from
  usual. Self-injury or aggression should be evaluated by health professionals.
- Never suggest, change or stop medication.
"""


@dataclass(frozen=True)
class ConditionGroup:
    """Codes of one condition; each code becomes its own catalog row."""

    abbreviation: str
    category: str
    guidance: str
    guidance_source: str
    codes: list[tuple[CodeSystem, str, str]]


GROUPS = [
    ConditionGroup(
        abbreviation="TEA",
        category="neurodevelopmental",
        guidance=ASD_GUIDANCE,
        guidance_source=NIMH_ASD,
        codes=[
            (CID_10, "F84.0", "Autismo infantil"),
            (CID_10, "F84.1", "Autismo atípico"),
            (CID_10, "F84.5", "Síndrome de Asperger"),
            (CID_10, "F84.8", "Outros transtornos globais do desenvolvimento"),
            (
                CID_10,
                "F84.9",
                "Transtornos globais não especificados do desenvolvimento",
            ),
            (
                CID_11,
                "6A02.0",
                (
                    "Transtorno do espectro autista sem deficiência intelectual e com "
                    "comprometimento leve ou ausente da linguagem funcional"
                ),
            ),
            (
                CID_11,
                "6A02.1",
                (
                    "Transtorno do espectro autista com deficiência intelectual e com "
                    "comprometimento leve ou ausente da linguagem funcional"
                ),
            ),
            (
                CID_11,
                "6A02.2",
                (
                    "Transtorno do espectro autista sem deficiência intelectual e com "
                    "linguagem funcional prejudicada"
                ),
            ),
            (
                CID_11,
                "6A02.3",
                (
                    "Transtorno do espectro autista com deficiência intelectual e com "
                    "linguagem funcional prejudicada"
                ),
            ),
            (
                CID_11,
                "6A02.5",
                (
                    "Transtorno do espectro autista com deficiência intelectual e com "
                    "ausência de linguagem funcional"
                ),
            ),
            (CID_11, "6A02.Y", "Outro transtorno do espectro autista especificado"),
            (CID_11, "6A02.Z", "Transtorno do espectro autista, não especificado"),
        ],
    ),
    ConditionGroup(
        abbreviation="TDAH",
        category="neurodevelopmental",
        guidance=ADHD_GUIDANCE,
        guidance_source=NIMH_ADHD,
        codes=[
            (CID_10, "F90.0", "Distúrbios da atividade e da atenção"),
            (CID_10, "F90.1", "Transtorno hipercinético de conduta"),
            (CID_10, "F90.8", "Outros transtornos hipercinéticos"),
            (CID_10, "F90.9", "Transtorno hipercinético não especificado"),
            (
                CID_11,
                "6A05.0",
                "TDAH, apresentação predominantemente desatenta",
            ),
            (
                CID_11,
                "6A05.1",
                "TDAH, apresentação predominantemente hiperativa-impulsiva",
            ),
            (CID_11, "6A05.2", "TDAH, apresentação combinada"),
            (CID_11, "6A05.Y", "TDAH, outra apresentação especificada"),
            (CID_11, "6A05.Z", "TDAH, apresentação não especificada"),
        ],
    ),
    ConditionGroup(
        abbreviation="TOD",
        category="disruptive_behavior",
        guidance=ODD_GUIDANCE,
        guidance_source=CDC_ODD,
        codes=[
            (CID_10, "F91.3", "Distúrbio desafiador e de oposição"),
            (
                CID_11,
                "6C90.00",
                (
                    "Transtorno opositor desafiador com irritabilidade-raiva crônica e "
                    "emoções pró-sociais limitadas"
                ),
            ),
            (
                CID_11,
                "6C90.01",
                (
                    "Transtorno opositor desafiador com irritabilidade-raiva crônica e "
                    "emoções pró-sociais típicas"
                ),
            ),
            (
                CID_11,
                "6C90.10",
                (
                    "Transtorno opositor desafiador sem irritabilidade-raiva crônica e "
                    "com emoções pró-sociais limitadas"
                ),
            ),
            (
                CID_11,
                "6C90.11",
                (
                    "Transtorno opositor desafiador sem irritabilidade-raiva crônica e "
                    "com emoções pró-sociais típicas"
                ),
            ),
        ],
    ),
    ConditionGroup(
        abbreviation="DI",
        category="neurodevelopmental",
        guidance=ID_GUIDANCE,
        guidance_source=BCCAMPUS_ID,
        codes=[
            (CID_10, "F70", "Retardo mental leve"),
            (CID_10, "F71", "Retardo mental moderado"),
            (CID_10, "F72", "Retardo mental grave"),
            (CID_10, "F73", "Retardo mental profundo"),
            (CID_10, "F78", "Outro retardo mental"),
            (CID_10, "F79", "Retardo mental não especificado"),
            (CID_11, "6A00.0", "Transtorno do desenvolvimento intelectual leve"),
            (CID_11, "6A00.1", "Transtorno do desenvolvimento intelectual moderado"),
            (CID_11, "6A00.2", "Transtorno do desenvolvimento intelectual grave"),
            (CID_11, "6A00.3", "Transtorno do desenvolvimento intelectual profundo"),
            (
                CID_11,
                "6A00.4",
                "Transtorno do desenvolvimento intelectual, provisório",
            ),
            (
                CID_11,
                "6A00.Z",
                "Transtorno do desenvolvimento intelectual, não especificado",
            ),
        ],
    ),
]


async def seed_clinical_conditions() -> None:
    async with SessionLocal() as db, db.begin():
        categories = ConditionCategoryRepository(db)
        category_ids = {}
        for data in CATEGORIES:
            category = await categories.get_by_slug(data.slug)
            if category is None:
                category = await categories.create(data)
                print(f"Created category {data.slug}.")
            category_ids[data.slug] = category.id

        conditions = ClinicalConditionRepository(db)
        for group in GROUPS:
            for system, code, name in group.codes:
                if await conditions.get_by_code(system, code) is not None:
                    print(f"Skipped {system} {code}: already exists.")
                    continue
                await conditions.create(
                    ClinicalConditionCreate(
                        system=system,
                        code=code,
                        name=name,
                        abbreviation=group.abbreviation,
                        category_id=category_ids[group.category],
                        guidance=group.guidance,
                        guidance_source=group.guidance_source,
                    )
                )
                print(f"Created {system} {code}.")


if __name__ == "__main__":
    asyncio.run(seed_clinical_conditions())
