import java.util.*;

public final class AttendanceRegression {
    public static void main(String[] args) {
        Object actual0 = Attendance.visitors(List.of());
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Attendance case 0: expected " + 0 + ", got " + actual0);
        }
        Object actual1 = Attendance.visitors(List.of("A", "a", " A ", " "));
        if (!Objects.equals(actual1, 2)) {
            throw new AssertionError("Attendance case 1: expected " + 2 + ", got " + actual1);
        }
        Object actual2 = Attendance.visitors(List.of("X", "X ", "X"));
        if (!Objects.equals(actual2, 1)) {
            throw new AssertionError("Attendance case 2: expected " + 1 + ", got " + actual2);
        }
        System.out.println("PASS regression");
    }
}
