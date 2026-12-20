import java.util.*;

public final class MarketRegression {
    public static void main(String[] args) {
        Object actual0 = Market.zone(false,true);
        if (!Objects.equals(actual0, "Bulk")) {
            throw new AssertionError("Market case 0: expected " + "Bulk" + ", got " + actual0);
        }
        Object actual1 = Market.zone(true,false);
        if (!Objects.equals(actual1, "Cold")) {
            throw new AssertionError("Market case 1: expected " + "Cold" + ", got " + actual1);
        }
        Object actual2 = Market.zone(false,false);
        if (!Objects.equals(actual2, "Shelf")) {
            throw new AssertionError("Market case 2: expected " + "Shelf" + ", got " + actual2);
        }
        Object actual3 = Market.zone(true,true);
        if (!Objects.equals(actual3, "Cold")) {
            throw new AssertionError("Market case 3: expected " + "Cold" + ", got " + actual3);
        }
        System.out.println("PASS regression");
    }
}
