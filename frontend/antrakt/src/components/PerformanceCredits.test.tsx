import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import PerformanceCredits, { groupPerformanceCredits } from './PerformanceCredits';

jest.mock('@chakra-ui/react', () => {
    const React = require('react');
    return {
        Box: ({ as, to, children, 'aria-label': label }: any) => React.createElement(as || 'div', { ...(to ? { to } : {}), ...(label ? { 'aria-label': label } : {}) }, children),
        Flex: ({ children }: any) => <div>{children}</div>,
        usePrefersReducedMotion: () => false,
        SimpleGrid: ({ children }: any) => <div>{children}</div>,
        Heading: ({ as, children }: any) => React.createElement(as || 'h2', {}, children),
        Text: ({ as, to, children }: any) => React.createElement(as || 'p', to ? { to } : {}, children),
    };
});

it('combines identically named productions and preserves unlinked historical roles', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: 7, title: 'Одинаковое название', role: 'Первая роль', legacy: false },
        { performance_id: 9, title: 'Одинаковое название', role: 'Вторая роль', legacy: false },
        { performance_id: null, title: 'Историческая постановка', role: 'Сохранённая роль', legacy: true },
    ]} /></MemoryRouter>);
    const links = screen.queryAllByRole('link');
    expect(links).toHaveLength(0);
    expect(screen.getAllByRole('heading', { level: 4 })).toHaveLength(2);
    expect(screen.getByText('Первая роль / Вторая роль')).toBeInTheDocument();
    expect(screen.getByText('Историческая постановка').closest('a')).toBeNull();
    expect(screen.getByText('Сохранённая роль')).toBeInTheDocument();
});

it('keeps the target after a production is renamed', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: 7, title: 'Новое название', year: 2020, team: 'Коллектив', legacy: false },
    ]} /></MemoryRouter>);
    expect(screen.getByRole('link', { name: 'Открыть спектакль «Новое название»' })).toHaveAttribute('href', '/performance/7');
    expect(screen.getByText('Год: 2020')).toBeInTheDocument();
    expect(screen.getByText('Коллектив: Коллектив')).toBeInTheDocument();
});

it('shows actual participation dates in theatre time and keeps undated history explicit', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: 7, title: 'Постановка', role: 'Руслан / Финн', legacy: false,
          shows: [{ show_id: 10, show_datetime: '2036-11-20T08:00:00Z', role: 'Руслан' }],
          undated_roles: ['Финн'] },
    ]} /></MemoryRouter>);
    expect(screen.getByText('Руслан — 20.11.2036, 15:00')).toBeInTheDocument();
    expect(screen.getByText('Финн — Дата показа не указана')).toBeInTheDocument();
});

it('restores legacy navigation on the entire card without changing its history', () => {
    const credit: any = { performance_id: null, title: '  Гамлет  ', role: 'Принц Датский', legacy: true };
    render(<MemoryRouter initialEntries={['/actor/1']}><Routes>
        <Route path="/actor/1" element={<PerformanceCredits credits={[credit]} performances={[{ id: 12, title: 'ГАМЛЕТ' }]} />} />
        <Route path="/performance/12" element={<p>Открыта карточка постановки</p>} />
    </Routes></MemoryRouter>);
    expect(screen.getByText('Дата показа не указана').closest('a')).toHaveAttribute('href', '/performance/12');
    fireEvent.click(screen.getByText('Принц Датский'));
    expect(screen.getByText('Открыта карточка постановки')).toBeInTheDocument();
    expect(credit.performance_id).toBeNull();
    expect(credit).not.toHaveProperty('shows');
});

it('does not pick a production for ambiguous, missing or merely similar titles', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: null, title: 'Одинаковое название', role: 'Роль', legacy: true },
        { performance_id: null, title: 'Гамлет', role: 'Принц', legacy: true },
        { performance_id: null, title: 'Удалённая постановка', role: 'Роль', legacy: true },
    ]} performances={[
        { id: 1, title: 'Одинаковое название' }, { id: 2, title: 'Одинаковое название' },
        { id: 3, title: 'Гамлет. Новая версия' }, { id: 4, title: 'Удалённая постановка', deleted_at: '2026-01-01' },
    ]} /></MemoryRouter>);
    expect(screen.queryAllByRole('link')).toHaveLength(0);
});

it('prefers a saved ID and treats duplicate index entries for one production as one match', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: 7, title: 'Спектакль', legacy: false },
        { performance_id: null, title: 'Премьера', legacy: true },
    ]} performances={[{ id: 99, title: 'Спектакль' }, { id: 10, title: 'Премьера' }, { id: 10, title: 'Премьера' }]} /></MemoryRouter>);
    expect(screen.getAllByRole('link').map(link => link.getAttribute('href'))).toEqual(['/performance/7', '/performance/10']);
});

it('groups seven legacy and seven linked entries into seven productions without losing facts', () => {
    const input = Array.from({ length: 7 }, (_, index) => [
        { performance_id: null, title: `Спектакль ${index}`, role: 'Первая / Вторая', legacy: true },
        { performance_id: index + 1, title: `Спектакль ${index}`, role: 'Вторая', legacy: false,
          shows: [{ show_id: index + 10, show_datetime: '2036-11-20T08:00:00Z', role: 'Вторая' }] },
    ]).flat();
    const before = JSON.stringify(input);
    const grouped = groupPerformanceCredits(input);
    expect(grouped).toHaveLength(7);
    for (const credit of grouped) {
        expect(credit.role).toBe('Первая / Вторая');
        expect(credit.shows).toHaveLength(1);
        expect(credit.undated_roles).toEqual(['Первая', 'Вторая']);
    }
    expect(groupPerformanceCredits(grouped)).toEqual(grouped);
    expect(JSON.stringify(input)).toBe(before);
});

it('counts one title once across different record IDs and legacy history', () => {
    const grouped = groupPerformanceCredits([
        { performance_id: 7, title: 'Постановка', role: 'Первая', legacy: false },
        { performance_id: 9, title: 'Постановка', role: 'Вторая', legacy: false },
        { performance_id: null, title: 'Постановка', role: 'Старая', legacy: true },
    ]);
    expect(grouped).toHaveLength(1);
    expect(grouped[0].performance_id).toBeNull();
    expect(grouped[0].role).toBe('Первая / Вторая / Старая');
});

it('deduplicates dated participation while preserving all undated roles and production metadata', () => {
    const show = { show_id: 10, show_datetime: '2036-11-20T08:00:00Z', role: 'Руслан' };
    const grouped = groupPerformanceCredits([
        { performance_id: 7, title: 'Постановка', role: 'Руслан', shows: [show], legacy: false, year: 2020, team: 'Первая труппа' },
        { performance_id: 7, title: 'Постановка', role: 'Финн', shows: [show], undated_roles: ['Финн'], legacy: false, year: 2021, team: 'Вторая труппа' },
    ]);
    expect(grouped).toHaveLength(1);
    expect(grouped[0].shows).toEqual([show]);
    expect(grouped[0].role).toBe('Руслан / Финн');
    expect(grouped[0].undated_roles).toEqual(['Финн']);
    expect(grouped[0].years).toEqual([2020, 2021]);
    expect(grouped[0].teams).toEqual(['Первая труппа', 'Вторая труппа']);
});

it('renders compact credits without the removed promotional labels', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: 7, title: 'Руслан', role: 'Финн', legacy: false },
    ]} /></MemoryRouter>);
    expect(screen.queryByText('История участия')).toBeNull();
    expect(screen.queryByText('Открыть спектакль')).toBeNull();
    expect(screen.getByText('Финн').closest('a')).toHaveAttribute('href', '/performance/7');
});

it('counts one production across years, teams, show times and slash-separated roles', () => {
    const grouped = groupPerformanceCredits([
        { performance_id: null, title: '  ГАМЛЕТ ', role: 'Принц/Тень', year: 2020, team: 'Первая', legacy: true },
        { performance_id: null, title: 'Гамлет', role: 'Тень / Король', year: 2021, team: 'Вторая', legacy: true },
        ...[8, 10].map((hour, index) => ({ performance_id: 7, title: 'Гамлет', role: 'Принц', legacy: false,
            shows: [{ show_id: index + 1, show_datetime: `2036-11-20T${String(hour).padStart(2, '0')}:00:00Z`, role: 'Принц' }] })),
    ]);
    expect(grouped).toHaveLength(1);
    expect(grouped[0].role).toBe('Принц / Тень / Король');
    expect(grouped[0].shows).toHaveLength(2);
    expect(grouped[0].years).toEqual([2020, 2021]);
    expect(groupPerformanceCredits(grouped)).toEqual(grouped);
});
