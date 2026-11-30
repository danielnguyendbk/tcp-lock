const timeZone = 'Asia/Ho_Chi_Minh'
export const clock = new Intl.DateTimeFormat('vi-VN', { timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
export const calendar = new Intl.DateTimeFormat('vi-VN', { timeZone, dateStyle: 'medium' })
export const dateKey = new Intl.DateTimeFormat('en-CA', { timeZone })
export const utc = (local: string) => new Date(local + '+07:00').toISOString()
