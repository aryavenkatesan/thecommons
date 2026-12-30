// The short introduction on each town's page (/towns/<slug>). Edit the text freely.
// Which towns exist comes from the database: a town missing here still gets a page,
// with a general introduction instead.
const TOWN_INTROS: Record<string, string> = {
    apex:
        'Apex is a town in western Wake County that grew up around a railroad stop, said to be named for the highest point on the line. Its historic downtown runs along Salem Street, the setting for many of the town’s festivals and markets.',
    bynum:
        'Bynum is a small former mill village on the Haw River in Chatham County, just north of Pittsboro. Neighbors gather at the old general store, home of the Bynum Front Porch music series.',
    carrboro:
        'Carrboro is a former mill and railroad town in Orange County, right next door to Chapel Hill. It is known for live music at Cat’s Cradle, a long-running farmers’ market at the Town Commons, and an independent streak.',
    cary:
        'Cary is a large Wake County town between Raleigh and Research Triangle Park. Concerts at Koka Booth Amphitheatre, Downtown Cary Park and the town’s arts and community centers keep its calendar busy.',
    'chapel-hill':
        'Chapel Hill is home to the University of North Carolina, and campus life spills onto Franklin Street all year. Expect concerts, lectures, museum exhibits and games alongside neighborhood gatherings.',
    durham:
        'Durham is a former tobacco city that is now home to Duke University, a busy restaurant scene and the Durham Bulls. Performances at DPAC, events on the American Tobacco Campus and markets at Durham Central Park bring people downtown.',
    hillsborough:
        'Hillsborough is the seat of Orange County, a colonial-era town on the Eno River. Its walkable downtown, Riverwalk and community of writers and artists shape much of what happens here.',
    morrisville:
        'Morrisville sits between Raleigh, Cary and Durham, close to the airport and Research Triangle Park. It is a center for cricket, played at Church Street Park, and its events reflect a diverse, international community.',
    pittsboro:
        'Pittsboro is the seat of Chatham County, built around a historic courthouse in the middle of downtown. Local shops, farms and nearby Jordan Lake and the Haw River set the tone for its events.',
    raleigh:
        'Raleigh is North Carolina’s capital and the seat of Wake County. State museums, downtown festivals, live music and North Carolina State University give it one of the fullest event calendars in the region.',
    'siler-city':
        'Siler City is in western Chatham County, with a historic downtown of shops and artists’ studios. Markets, music and community gatherings bring together longtime residents and newer neighbors.',
    'wake-forest':
        'Wake Forest, in northern Wake County, was the original home of Wake Forest University before the school moved to Winston-Salem. Its historic downtown around White Street hosts festivals, music and markets.',
};

export function getTownIntro(slug: string, name: string): string {
    return (
        TOWN_INTROS[slug] ??
        `Find out what’s happening in ${name}, North Carolina. We gather events from local calendars and from neighbors who post their own.`
    );
}
