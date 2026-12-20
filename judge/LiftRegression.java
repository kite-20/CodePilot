import java.util.*;

public final class LiftRegression {
    public static void main(String[] args) {
        Object actual0 = Lift.trips(0);
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Lift case 0: expected " + 0 + ", got " + actual0);
        }
        Object actual1 = Lift.trips(1);
        if (!Objects.equals(actual1, 1)) {
            throw new AssertionError("Lift case 1: expected " + 1 + ", got " + actual1);
        }
        Object actual2 = Lift.trips(8);
        if (!Objects.equals(actual2, 1)) {
            throw new AssertionError("Lift case 2: expected " + 1 + ", got " + actual2);
        }
        Object actual3 = Lift.trips(17);
        if (!Objects.equals(actual3, 3)) {
            throw new AssertionError("Lift case 3: expected " + 3 + ", got " + actual3);
        }
        Object actual4 = Lift.trips(Integer.MAX_VALUE);
        if (!Objects.equals(actual4, 268435456)) {
            throw new AssertionError("Lift case 4: expected " + 268435456 + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
