import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import PerformanceCredits from './PerformanceCredits';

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

it('uses IDs for identically named productions and preserves unlinked historical roles', () => {
    render(<MemoryRouter><PerformanceCredits credits={[
        { performance_id: 7, title: 'Одинаковое название', role: 'Первая роль', legacy: false },
        { performance_id: 9, title: 'Одинаковое название', role: 'Вторая роль', legacy: false },
        { performance_id: null, title: 'Историческая постановка', role: 'Сохранённая роль', legacy: true },
    ]} /></MemoryRouter>);
    const links = screen.getAllByRole('link');
    expect(links.map(link => link.getAttribute('href'))).toEqual(['/performance/7', '/performance/9']);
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
