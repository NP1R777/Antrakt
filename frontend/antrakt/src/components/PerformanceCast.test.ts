// Grouping tests do not mount UI; exercise real Chakra components in the browser checks.
jest.mock('@chakra-ui/react', () => ({}));
jest.mock('@chakra-ui/icons', () => ({}));

import { groupCastMembers, CastMember } from './PerformanceCast';

const rows: CastMember[] = [
    { actor: 7, actor_name: 'Актёр', role: 'Руслан', show_datetime: '2036-11-20T08:00:00Z' },
    { actor: 7, actor_name: 'Актёр', role: 'Финн/Руслан', show_datetime: '2036-11-20T10:00:00Z' },
    { actor: 7, actor_name: 'Актёр', role: 'Финн', show_datetime: '2036-11-20T10:00:00Z' },
    { actor: 7, actor_name: 'Актёр', role: 'Старая роль' },
];

it('shows one person across roles and shows, preserving the role for each date', () => {
    const before = JSON.stringify(rows);
    const grouped = Array.from(groupCastMembers(rows).values());
    expect(grouped).toHaveLength(1);
    expect(grouped[0].member.role).toBe('Руслан / Финн / Старая роль');
    expect(grouped[0].rolesByDate).toEqual({
        '2036-11-20T08:00:00Z': ['Руслан'],
        '2036-11-20T10:00:00Z': ['Финн', 'Руслан'],
    });
    expect(grouped[0].dates).toHaveLength(2);
    expect(grouped[0].undatedRoles).toEqual(['Старая роль']);
    expect(JSON.stringify(rows)).toBe(before);
});

it('keeps only roles of the selected show when grouping a filtered cast', () => {
    const grouped = Array.from(groupCastMembers(rows.filter(row => row.show_datetime === rows[0].show_datetime)).values());
    expect(grouped).toHaveLength(1);
    expect(grouped[0].member.role).toBe('Руслан');
    expect(grouped[0].undated).toBe(false);
});

it('keeps different linked people separate and combines repeated guests by normalized name', () => {
    const grouped = Array.from(groupCastMembers([
        { actor: 1, actor_name: 'Имя', role: 'Первая' },
        { actor: 2, actor_name: 'Имя', role: 'Вторая' },
        { director: 1, actor_name: 'Имя', role: 'Третья' },
        { actor_name: ' Гость ', role: 'Первая' },
        { actor_name: 'ГОСТЬ', role: 'Вторая / Первая' },
    ]).values());
    expect(grouped).toHaveLength(4);
    expect(grouped[3].member.role).toBe('Первая / Вторая');
});
