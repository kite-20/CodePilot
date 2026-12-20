import java.util.*;

public final class LiftTest {
    public static void main(String[] args) {
        Object actual0 = Lift.trips(9);
        if (!Objects.equals(actual0, 2)) {
            throw new AssertionError("Lift case 0: expected " + 2 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
