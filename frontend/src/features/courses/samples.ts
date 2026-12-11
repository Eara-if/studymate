export const presetCourse = {
  name: '高等数学',
  topics: ['函数与极限', '导数与微分', '不定积分'],
}

export const courseNameLimit = 60

const storageKey = 'studymate.course-preview.v1'

interface CoursePreview {
  selectedPreset: boolean
  personalCourses: string[]
}

export function readCoursePreview(): CoursePreview {
  const empty = { selectedPreset: false, personalCourses: [] }
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null')
    if (!saved || !Array.isArray(saved.personalCourses)) return empty

    return {
      selectedPreset: saved.selectedPreset === true,
      personalCourses: saved.personalCourses.filter(
        (name: unknown): name is string =>
          typeof name === 'string' && name.trim() === name && name.length > 0 &&
          name.length <= courseNameLimit,
      ),
    }
  } catch {
    return empty
  }
}

export function saveCoursePreview(preview: CoursePreview) {
  try {
    sessionStorage.setItem(storageKey, JSON.stringify(preview))
  } catch {
    // The current page still works when the browser blocks storage.
  }
}
