import java.util.*;

public final class NightShowTest {
    public static void main(String[] args) {
        Object actual0 = NightShow.open(23);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("NightShow case 0: expected " + true + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
