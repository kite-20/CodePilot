import java.util.*;

public final class TideTest {
    public static void main(String[] args) {
        Object actual0 = Tide.shallow(7);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("Tide case 0: expected " + true + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
