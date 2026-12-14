// datetime-local values in the admin form are theatre time, regardless of browser location.
export const showTimestamp = (value: string) => new Date(
    /(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}+07:00`
).getTime();

export const formatShowDate = (value: string) => new Intl.DateTimeFormat('ru-RU', {
    timeZone: 'Asia/Krasnoyarsk', day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
}).format(new Date(showTimestamp(value)));
